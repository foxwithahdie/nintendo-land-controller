/* Compile the actual Vanilla source; discard unrelated functions at link time.
 * No network, helper process, SDL window or privileged operation is used.
 */
#include <assert.h>
#include <stdio.h>
#include "../vanilla/gui/menu/menu_sync.c"

static int call_order;
static int transition_layer;
static vui_context_t *expected_context;
static vui_button_callback_t error_ack;
static void *error_ack_data;
static int main_menu_calls;

void vanilla_stop(void)
{
    assert(call_order == 0);
    call_order = 1;
}

void vpi_stop_pipe(void)
{
    assert(call_order == 1);
    call_order = 2;
}

void vpi_menu_main(vui_context_t *vui, void *data)
{
    assert(vui == expected_context);
    assert((intptr_t)data == 1);
    ++main_menu_calls;
}

void vui_transition_fade_layer_out(vui_context_t *vui, int layer,
                                 vui_callback_t callback, void *data)
{
    assert(call_order == 2);
    assert(vui == expected_context);
    assert(layer == transition_layer);
    assert(callback == vpi_menu_main);
    assert((intptr_t)data == 1);
    call_order = 3;
    /* Exercise the destination; do not invoke sync startup again. */
    callback(vui, data);
}

int vpi_menu_show_error(vui_context_t *vui, int status, int fade_fglayer,
                        vui_button_callback_t callback, void *data)
{
    assert(vui == expected_context);
    assert(status == -123);
    assert(fade_fglayer == 1);
    assert(call_order == 0);
    error_ack = callback;
    error_ack_data = data;
    return 19;
}

static void reset_test(int layer)
{
    call_order = 0;
    main_menu_calls = 0;
    transition_layer = layer;
}

static void assert_completed(void)
{
    assert(call_order == 3);
    assert(main_menu_calls == 1);
}

int main(void)
{
    /* The stub callbacks compare this opaque pointer but never dereference it. */
    int context_token;
    expected_context = (vui_context_t *)&context_token;

    reset_test(7);
    vpi_sync_menu_back_action(expected_context, 0, (void *)(intptr_t)7);
    assert_completed();
    puts("PASS: symbol-screen cancel stops sync, stops pipe, then returns to main.");

    reset_test(11);
    sync_fglayer = 11;
    cancel_sync(expected_context, 0, NULL);
    assert_completed();
    puts("PASS: active-sync cancel stops sync, stops pipe, then returns to main.");

    reset_test(19);
    error_ack = NULL;
    vpi_sync_show_error(expected_context, (void *)(intptr_t)-123);
    assert(call_order == 0 && main_menu_calls == 0);
    assert(error_ack != NULL && sync_fglayer == 19);
    error_ack(expected_context, 0, error_ack_data);
    assert_completed();
    puts("PASS: error stays visible until acknowledgement, then cleans up and returns to main.");
    return 0;
}
