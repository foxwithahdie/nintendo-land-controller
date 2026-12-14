#define _POSIX_C_SOURCE 200809L
#include <SDL.h>
#include <dirent.h>
#include <errno.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

/*
 * controller-check: finds the controller Nintendo Land should use and verifies it.
 *
 * Uses the same system SDL2 controller and sensor API as Vanilla
 * (vanilla/gui/ui/ui_sdl.c), so a pass here means Vanilla can see the inputs.
 *
 *   --check           detect the controller and its capabilities (no input needed)
 *   --test [SECONDS]  also require every physical control to be exercised
 *
 * Output lines read by other programs:
 *   CONTROLLER: vvvv:pppp Name   the detected controller (nintendo-land, the app)
 *   WARN: ...                    usable, but the owner should know (the app)
 *   FAIL: ... Fix: ...           not usable, with what to do (the app)
 *
 * To support another controller, see docs/adding-a-controller.md.
 */
static volatile sig_atomic_t interrupted;
static void on_signal(int signo) { (void)signo; interrupted = 1; }

static unsigned read_hex(const char *path)
{
    FILE *f = fopen(path, "r");
    unsigned value = 0;
    if (f) { if (fscanf(f, "%x", &value) != 1) value = 0; fclose(f); }
    return value;
}

/* Supported USB controllers, in order of preference when several are plugged in.
 * The table is generated from data/controllers.json by CMake. */
struct pad_model {
    unsigned vendor, product;
    int playstation; /* PlayStation names, touchpad and Mute button */
    const char *name;
};
static const struct pad_model supported[] = {
#include "controller_list.h"
};
#define SUPPORTED_COUNT (sizeof(supported) / sizeof(supported[0]))

/* First entry of `supported` that is on the USB bus, or NULL */
static const struct pad_model *detect_usb(void)
{
    size_t best = SUPPORTED_COUNT;
    DIR *dir = opendir("/sys/bus/usb/devices");
    if (!dir) return NULL;
    struct dirent *entry;
    while ((entry = readdir(dir))) {
        char path[512];
        snprintf(path, sizeof(path), "/sys/bus/usb/devices/%s/idVendor", entry->d_name);
        unsigned vendor = read_hex(path);
        snprintf(path, sizeof(path), "/sys/bus/usb/devices/%s/idProduct", entry->d_name);
        unsigned product = read_hex(path);
        for (size_t i = 0; i < best; ++i)
            if (supported[i].vendor == vendor && supported[i].product == product) best = i;
    }
    closedir(dir);
    return best < SUPPORTED_COUNT ? &supported[best] : NULL;
}

/* Linux also offers the DualSense touchpad to the desktop as a mouse, which
 * would move the laptop pointer while playing. Returns 1 if that is still the
 * case, i.e. the udev rule from the README is not in effect. */
static int touchpad_moves_desktop_pointer(void)
{
    DIR *dir = opendir("/sys/class/input");
    if (!dir) return 0;
    struct dirent *entry;
    int active = 0;
    while (!active && (entry = readdir(dir))) {
        if (strncmp(entry->d_name, "event", 5)) continue;
        char path[512], text[512];
        snprintf(path, sizeof(path), "/sys/class/input/%s/device/name", entry->d_name);
        FILE *f = fopen(path, "r");
        if (!f) continue;
        int is_pad = fgets(text, sizeof(text), f) && strstr(text, "DualSense") && strstr(text, "Touchpad");
        fclose(f);
        if (!is_pad) continue;
        snprintf(path, sizeof(path), "/sys/class/input/%s/dev", entry->d_name);
        f = fopen(path, "r");
        if (!f) continue;
        unsigned major, minor;
        int have = fscanf(f, "%u:%u", &major, &minor) == 2;
        fclose(f);
        if (!have) continue;
        snprintf(path, sizeof(path), "/run/udev/data/c%u:%u", major, minor);
        active = 1;
        f = fopen(path, "r");
        if (!f) continue;
        while (fgets(text, sizeof(text), f))
            if (!strncmp(text, "E:LIBINPUT_IGNORE_DEVICE=1", 26)) active = 0;
        fclose(f);
    }
    closedir(dir);
    return active;
}

static int steam_running(void)
{
    DIR *dir = opendir("/proc");
    if (!dir) return 0;
    struct dirent *entry;
    int found = 0;
    while ((entry = readdir(dir))) {
        if (entry->d_name[0] < '0' || entry->d_name[0] > '9') continue;
        char path[512], name[64];
        struct stat info;
        snprintf(path, sizeof(path), "/proc/%s", entry->d_name);
        if (stat(path, &info) || info.st_uid != getuid()) continue;
        snprintf(path, sizeof(path), "/proc/%s/comm", entry->d_name);
        FILE *f = fopen(path, "r");
        if (!f) continue;
        if (fgets(name, sizeof(name), f)) {
            name[strcspn(name, "\r\n")] = 0;
            if (!strcmp(name, "steam") || !strcmp(name, "steamwebhelper")) found = 1;
        }
        fclose(f);
        if (found) break;
    }
    closedir(dir);
    return found;
}

static const SDL_GameControllerButton required_buttons[] = {
    SDL_CONTROLLER_BUTTON_A, SDL_CONTROLLER_BUTTON_B,
    SDL_CONTROLLER_BUTTON_X, SDL_CONTROLLER_BUTTON_Y,
    SDL_CONTROLLER_BUTTON_BACK, SDL_CONTROLLER_BUTTON_START,
    SDL_CONTROLLER_BUTTON_GUIDE, SDL_CONTROLLER_BUTTON_LEFTSTICK,
    SDL_CONTROLLER_BUTTON_RIGHTSTICK, SDL_CONTROLLER_BUTTON_LEFTSHOULDER,
    SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, SDL_CONTROLLER_BUTTON_DPAD_UP,
    SDL_CONTROLLER_BUTTON_DPAD_DOWN, SDL_CONTROLLER_BUTTON_DPAD_LEFT,
    SDL_CONTROLLER_BUTTON_DPAD_RIGHT
};

/* The name printed on the controller for an SDL button */
static const char *button_label(SDL_GameControllerButton button, int playstation)
{
    if (playstation) {
        switch (button) {
        case SDL_CONTROLLER_BUTTON_A: return "Cross";
        case SDL_CONTROLLER_BUTTON_B: return "Circle";
        case SDL_CONTROLLER_BUTTON_X: return "Square";
        case SDL_CONTROLLER_BUTTON_Y: return "Triangle";
        case SDL_CONTROLLER_BUTTON_BACK: return "Create";
        case SDL_CONTROLLER_BUTTON_START: return "Options";
        case SDL_CONTROLLER_BUTTON_GUIDE: return "PS";
        case SDL_CONTROLLER_BUTTON_LEFTSHOULDER: return "L1";
        case SDL_CONTROLLER_BUTTON_RIGHTSHOULDER: return "R1";
        case SDL_CONTROLLER_BUTTON_MISC1: return "Mute";
        case SDL_CONTROLLER_BUTTON_TOUCHPAD: return "touchpad press";
        default: break;
        }
    }
    switch (button) {
    case SDL_CONTROLLER_BUTTON_BACK: return "Minus";
    case SDL_CONTROLLER_BUTTON_START: return "Plus";
    case SDL_CONTROLLER_BUTTON_GUIDE: return "Home";
    case SDL_CONTROLLER_BUTTON_LEFTSHOULDER: return "L";
    case SDL_CONTROLLER_BUTTON_RIGHTSHOULDER: return "R";
    case SDL_CONTROLLER_BUTTON_LEFTSTICK: return "left stick click";
    case SDL_CONTROLLER_BUTTON_RIGHTSTICK: return "right stick click";
    case SDL_CONTROLLER_BUTTON_MISC1: return "Capture";
    default: return SDL_GameControllerGetStringForButton(button);
    }
}

/* Watch the controller until every control has been used, or time runs out */
static int input_test(SDL_GameController *controller, unsigned seconds, int playstation)
{
    unsigned char pad_reach = 0; /* bits: touchpad left, right, top, bottom */
    int seen_buttons[SDL_CONTROLLER_BUTTON_MAX] = {0};
    unsigned char axes[6] = {0};
    int gyro_axes[3] = {0};
    unsigned gyro_samples = 0;
    const char *axis_labels[] = {"left stick X", "left stick Y", "right stick X", "right stick Y",
                                 playstation ? "L2" : "ZL", playstation ? "R2" : "ZR"};
    SDL_JoystickID id = SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(controller));
    Uint32 started = SDL_GetTicks();
    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);
    printf("Physical input test (%u seconds maximum; Ctrl-C stops).\n", seconds);
    if (playstation) {
        puts("Press Cross/Circle/Square/Triangle, D-pad in all directions, Create/Options, PS, Mute, L1/R1 and both stick clicks.");
        puts("Slide a finger to all four edges of the touchpad and press it down once.");
    } else {
        puts("Press A/B/X/Y, D-pad in all directions, Plus/Minus, Home, Capture, L/R and both stick clicks.");
    }
    puts("Circle both sticks fully; press and release both triggers.");
    puts("Gently rotate the controller about all three axes (pitch, yaw, roll).");
    int complete = 0;
    while (!interrupted && SDL_GetTicks() - started < seconds * 1000u) {
        SDL_Event event;
        while (SDL_PollEvent(&event)) {
            if (playstation && event.type == SDL_CONTROLLERTOUCHPADMOTION && event.ctouchpad.which == id && pad_reach != 15) {
                if (event.ctouchpad.x < 0.2f) pad_reach |= 1;
                if (event.ctouchpad.x > 0.8f) pad_reach |= 2;
                if (event.ctouchpad.y < 0.2f) pad_reach |= 4;
                if (event.ctouchpad.y > 0.8f) pad_reach |= 8;
                if (pad_reach == 15) puts("Observed touchpad movement to all four edges.");
            }
            if (event.type == SDL_CONTROLLERSENSORUPDATE && event.csensor.which == id && event.csensor.sensor == SDL_SENSOR_GYRO) {
                ++gyro_samples;
                for (int a = 0; a < 3; ++a) {
                    if (!gyro_axes[a] && fabsf(event.csensor.data[a]) > 0.3f) {
                        gyro_axes[a] = 1;
                        printf("Observed gyro %s motion.\n", (const char *[]){"pitch", "yaw", "roll"}[a]);
                    }
                }
            }
        }
        if (!SDL_GameControllerGetAttached(controller)) {
            puts("Controller disconnected. Fix: reconnect the USB data cable and rerun the test.");
            return 1;
        }
        complete = 1;
        for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; ++b) {
            if (!seen_buttons[b] && SDL_GameControllerGetButton(controller, (SDL_GameControllerButton)b)) {
                seen_buttons[b] = 1;
                printf("Observed button: %s\n", button_label((SDL_GameControllerButton)b, playstation));
            }
        }
        for (size_t b = 0; b < sizeof(required_buttons) / sizeof(required_buttons[0]); ++b)
            if (!seen_buttons[required_buttons[b]]) complete = 0;
        if (SDL_GameControllerHasButton(controller, SDL_CONTROLLER_BUTTON_MISC1) && !seen_buttons[SDL_CONTROLLER_BUTTON_MISC1]) complete = 0;
        for (int a = 0; a < 6; ++a) {
            Sint16 value = SDL_GameControllerGetAxis(controller, (SDL_GameControllerAxis)a);
            unsigned char before = axes[a];
            if (a < 4) {
                if (value < -16000) axes[a] |= 1;
                if (value > 16000) axes[a] |= 2;
            } else {
                if (value < 2000) axes[a] |= 1;
                if (value > 16000) axes[a] |= 2;
            }
            if (before != 3 && axes[a] == 3) printf("Observed %s %s.\n", axis_labels[a], a < 4 ? "both directions" : "press/release");
            if (axes[a] != 3) complete = 0;
        }
        for (int a = 0; a < 3; ++a) if (!gyro_axes[a]) complete = 0;
        if (playstation && (pad_reach != 15 || !seen_buttons[SDL_CONTROLLER_BUTTON_TOUCHPAD])) complete = 0;
        if (complete) break;
        SDL_Delay(10);
    }
    printf("Gyro samples received: %u\n", gyro_samples);
    if (complete) {
        puts("PASS: required buttons, sticks, triggers, gyro motion and (DualSense) touchpad registered locally.");
        puts("Wii U input delivery and in-game motion accuracy are still untested.");
        return 0;
    }
    puts("INCOMPLETE: the following inputs were not observed (this does not prove a hardware fault):");
    for (size_t b = 0; b < sizeof(required_buttons) / sizeof(required_buttons[0]); ++b)
        if (!seen_buttons[required_buttons[b]]) printf("  button: %s\n", button_label(required_buttons[b], playstation));
    if (SDL_GameControllerHasButton(controller, SDL_CONTROLLER_BUTTON_MISC1) && !seen_buttons[SDL_CONTROLLER_BUTTON_MISC1]) printf("  button: %s\n", button_label(SDL_CONTROLLER_BUTTON_MISC1, playstation));
    if (playstation && !seen_buttons[SDL_CONTROLLER_BUTTON_TOUCHPAD]) puts("  touchpad press");
    if (playstation && pad_reach != 15) puts("  touchpad movement to all four edges");
    for (int a = 0; a < 6; ++a) if (axes[a] != 3) printf("  %s (%s)\n", axis_labels[a], a < 4 ? "move fully in both directions" : "press and release");
    for (int a = 0; a < 3; ++a) if (!gyro_axes[a]) printf("  gyro %s motion\n", (const char *[]){"pitch", "yaw", "roll"}[a]);
    puts("Fix: rerun --test and exercise each missing input. If gyro has no samples, consult Vanilla's Gyroscope Troubleshooting guide before any system changes.");
    return 1;
}

int main(int argc, char **argv)
{
    int test = argc > 1 && !strcmp(argv[1], "--test");
    unsigned seconds = 60;
    if (argc > 1 && (!strcmp(argv[1], "--help") || !strcmp(argv[1], "-h"))) {
        puts("Usage: controller-check [--check | --test [SECONDS]]\n--check checks USB, Steam, SDL mapping and sensor availability without exercising inputs.\n--test observes physical controls for 1–300 seconds (default 60). No root access is used.");
        return 0;
    }
    if (argc > 3 || (argc > 1 && !test && strcmp(argv[1], "--check")) || (argc == 3 && !test)) {
        fputs("Usage: controller-check [--check | --test [SECONDS]]\n", stderr);
        return 2;
    }
    if (argc == 3) {
        char *end;
        errno = 0;
        long value = strtol(argv[2], &end, 10);
        if (errno || end == argv[2] || *end || value < 1 || value > 300) {
            fputs("Test duration must be between 1 and 300 seconds.\n", stderr);
            return 2;
        }
        seconds = (unsigned)value;
    }
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (steam_running()) {
        puts("FAIL: Steam is running. Fix: choose Steam > Exit, then rerun; closing only its window is not enough.");
        return 1;
    }
    const struct pad_model *model = detect_usb();
    if (!model) {
        puts("FAIL: no supported controller on USB (Switch 1 Pro Controller or DualSense). Fix: plug one into the laptop with a USB data cable; a charge-only cable will not work.");
        return 1;
    }
    /* Same ignore-device override as Vanilla. Background events allow a terminal
     * diagnostic to read input without a focused SDL window. */
    SDL_SetHintWithPriority(SDL_HINT_GAMECONTROLLER_IGNORE_DEVICES, "", SDL_HINT_OVERRIDE);
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");
    if (SDL_Init(SDL_INIT_GAMECONTROLLER) < 0) {
        printf("FAIL: SDL controller initialization: %s. Fix: run this from your normal logged-in desktop session.\n", SDL_GetError());
        return 1;
    }
    int index = -1;
    for (int i = 0; i < SDL_NumJoysticks(); ++i) {
        if (SDL_IsGameController(i) && SDL_JoystickGetDeviceVendor(i) == model->vendor && SDL_JoystickGetDeviceProduct(i) == model->product) index = i;
    }
    if (index < 0) {
        printf("FAIL: USB controller is present but SDL cannot map/open the %s. Fix: close Steam, reconnect the cable, and run from the logged-in desktop.\n", model->name);
        SDL_Quit();
        return 1;
    }
    SDL_GameController *controller = SDL_GameControllerOpen(index);
    if (!controller) {
        printf("FAIL: SDL cannot open the controller: %s. Fix: close Steam and reconnect the USB cable; check device access if this persists.\n", SDL_GetError());
        SDL_Quit();
        return 1;
    }
    printf("CONTROLLER: %04x:%04x %s\n", model->vendor, model->product, model->name);
    printf("SDL reports \"%s\" (SDL %u.%u.%u)\n", SDL_GameControllerName(controller), SDL_MAJOR_VERSION, SDL_MINOR_VERSION, SDL_PATCHLEVEL);
    int result = 0;
    for (size_t b = 0; b < sizeof(required_buttons) / sizeof(required_buttons[0]); ++b) {
        if (!SDL_GameControllerHasButton(controller, required_buttons[b])) {
            printf("FAIL: SDL mapping lacks button %s. Fix: inspect SDL's controller mapping before playing.\n", button_label(required_buttons[b], model->playstation));
            result = 1;
        }
    }
    for (int a = 0; a < SDL_CONTROLLER_AXIS_MAX; ++a) {
        if (!SDL_GameControllerHasAxis(controller, (SDL_GameControllerAxis)a)) {
            printf("FAIL: SDL mapping lacks axis %s. Fix: inspect SDL's controller mapping before playing.\n", SDL_GameControllerGetStringForAxis((SDL_GameControllerAxis)a));
            result = 1;
        }
    }
    for (int s = 0; s < 2; ++s) {
        SDL_SensorType sensor = s ? SDL_SENSOR_ACCEL : SDL_SENSOR_GYRO;
        if (!SDL_GameControllerHasSensor(controller, sensor) || SDL_GameControllerSetSensorEnabled(controller, sensor, SDL_TRUE) < 0) {
            printf("FAIL: SDL cannot enable %s. Fix: close Steam and consult https://github.com/vanilla-wiiu/vanilla/wiki/Gyroscope-Troubleshooting before changing device permissions.\n", s ? "accelerometer" : "gyro");
            result = 1;
        }
    }
    if (model->playstation) {
        if (SDL_GameControllerGetNumTouchpads(controller) < 1) {
            puts("FAIL: SDL reports no touchpad on the DualSense. Fix: reconnect the USB cable and close Steam.");
            result = 1;
        }
        if (touchpad_moves_desktop_pointer())
            puts("WARN: the DualSense touchpad also moves the laptop pointer. Fix: open Nintendo Land and choose Fix pointer.");
    }
    if (!result) {
        puts("PASS: USB controller, SDL button/stick/trigger mapping, gyro and accelerometer are available.");
        if (test) result = input_test(controller, seconds, model->playstation);
        else puts("Physical button/stick/trigger movement and gyro motion require --test; a Wii U session remains untested.");
    }
    SDL_GameControllerClose(controller);
    SDL_Quit();
    return result;
}
