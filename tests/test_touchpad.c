/*
 * Tests vanilla/gui/ui/ui_sdl_pad.h (controller touchpad -> GamePad touch).
 * The three functions it calls are replaced by recorders, so no window,
 * controller or Wii U is needed. Run with tests/test-touchpad.
 */
#include <assert.h>
#include <stdio.h>

#include "ui/ui_sdl_pad.h"
#include "ui/ui_sdl_pointer.h"

static int touch_x, touch_y;               /* last value sent to the Wii U */
static int down_x, down_y, up_x, up_y;     /* last menu press and release */
static int touches, downs, ups;

void vanilla_set_touch(int x, int y) { touch_x = x; touch_y = y; ++touches; }
void vui_process_mousedown(vui_context_t *c, int x, int y) { (void)c; down_x = x; down_y = y; ++downs; }
void vui_process_mouseup(vui_context_t *c, int x, int y) { (void)c; up_x = x; up_y = y; ++ups; }

int main(void)
{
    static vui_context_t vui;
    vui.screen_width = 854;
    vui.screen_height = 480;
    vui.game_mode = 1;
    vui_pad_t pad = {0};
    int x, y;

    /* Pad corners are screen corners, and out-of-range values are clamped */
    vui_pad_finger(&vui, &pad, 0, 0);
    vui_pad_point(&vui, &pad, &x, &y);
    assert(x == 0 && y == 0);
    vui_pad_finger(&vui, &pad, 1.5f, 1.0f);
    vui_pad_point(&vui, &pad, &x, &y);
    assert(x == 853 && y == 479);
    assert(touches == 0); /* resting a finger never touches */

    /* Press, drag, release */
    vui_pad_finger(&vui, &pad, 0.5f, 0.5f);
    vui_pad_click(&vui, &pad, 1);
    assert(touch_x == 427 && touch_y == 240);
    vui_pad_finger(&vui, &pad, 1, 0);
    assert(touch_x == 853 && touch_y == 0);
    vui_pad_click(&vui, &pad, 0);
    assert(touch_x == -1 && touch_y == -1 && !pad.pressed);

    /* Lifting the finger or unplugging never leaves a touch stuck */
    vui_pad_click(&vui, &pad, 1);
    vui_pad_lift(&vui, &pad);
    assert(touch_x == -1 && !pad.pressed && !pad.touching);
    vui_pad_click(&vui, &pad, 1);
    assert(!pad.pressed); /* no finger, no press */
    vui_pad_finger(&vui, &pad, 0.5f, 0.5f);
    vui_pad_click(&vui, &pad, 1);
    vui_pad_reset(&vui, &pad);
    assert(touch_x == -1 && !pad.pressed && !pad.touching);

    /* Opening the menu mid-press releases the game touch */
    vui_pad_finger(&vui, &pad, 0.5f, 0.5f);
    vui_pad_click(&vui, &pad, 1);
    vui.show_hud = 1;
    vui_pad_sync(&vui, &pad);
    assert(touch_x == -1 && !pad.pressed && downs == 0 && ups == 0);

    /* In menus a press is a click at the same spot */
    vui_pad_click(&vui, &pad, 1);
    assert(downs == 1 && down_x == 427 && down_y == 240);
    vui_pad_click(&vui, &pad, 0);
    assert(ups == 1 && up_x == 427 && up_y == 240);

    /* A forced release in a menu must not activate the button */
    vui_pad_click(&vui, &pad, 1);
    vui_pad_reset(&vui, &pad);
    assert(ups == 2 && up_x == -1 && up_y == -1);

    /* The fingertip is drawn on the touch point, hovering and pressed */
    static uint8_t art[96 * 96 * 4];
    for (int i = 0; i <= 1; ++i) {
        vui_pointer_pixels(art, 96, (float) i);
        const int tip_x = (int) (96 * VUI_POINTER_TIP_X), tip_y = (int) (96 * VUI_POINTER_TIP_Y);
        assert(art[((tip_y + 3) * 96 + tip_x) * 4 + 3] == 255); /* just inside the tip */
        assert(art[3] == 0);                                     /* clear corner */
    }

    puts("PASS: touchpad mapping, drag, release and menu clicks");
    return 0;
}
