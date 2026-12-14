/* The phone game has touch controls rather than gameplay key events. Keep one pointer per action
 * so keyboard/VNC can hold direction and jump/throw together. Coordinates are for the default HUD. */
static const unsigned leps_control_keys[] = { VK_LEFT, 'A', VK_RIGHT, 'D', VK_UP, 'W', VK_SPACE, VK_CONTROL, 'X' };
static const unsigned leps_control_actions[] = { 0, 0, 1, 1, 2, 2, 2, 3, 3 };
static const int leps_control_xy[4][2] = { {90,410}, {258,410}, {683,400}, {735,260} };
static unsigned leps_held_keys;

/* WM_KEY* virtual keys and WM_CHAR depend on the active layout. The Set 1
 * scan code in lParam still identifies the physical A/D/W/X positions. */
static WPARAM leps_physical_key(WPARAM key, LPARAM message) {
    if (!(message & 0x01000000)) {
        switch ((message >> 16) & 0xff) {
        case 0x1e: return 'A';
        case 0x20: return 'D';
        case 0x11: return 'W';
        case 0x2d: return 'X';
        }
    }
    return key;
}

static void leps_control_pointer(unsigned action, int down) {
    int x = leps_control_xy[action][0] * g_win_w / 800;
    int y = leps_control_xy[action][1] * g_win_h / 480;
    send_pointer(down ? 0 : 2, x, y, 0x10000u + action);
    lg("  keyboard touch action=%u down=%d", action, down);
}

static int leps_key_pointer(WPARAM key, int down) {
    unsigned i, j, mask, before, after, action;
    for (i = 0; i < sizeof leps_control_keys / sizeof leps_control_keys[0]; ++i) {
        if (key != leps_control_keys[i]) continue;
        action = leps_control_actions[i]; mask = 0;
        for (j = 0; j < sizeof leps_control_keys / sizeof leps_control_keys[0]; ++j)
            if (leps_control_actions[j] == action) mask |= 1u << j;
        before = leps_held_keys & mask;
        if (down) leps_held_keys |= 1u << i; else leps_held_keys &= ~(1u << i);
        after = leps_held_keys & mask;
        if (!before && after) leps_control_pointer(action, 1);
        if (before && !after) leps_control_pointer(action, 0);
        return 1;
    }
    return 0;
}

static void leps_release_keys(void) {
    unsigned i;
    for (i = 0; i < sizeof leps_control_keys / sizeof leps_control_keys[0]; ++i)
        if (leps_held_keys & (1u << i)) leps_key_pointer(leps_control_keys[i], 0);
}

static int leps_control_char(WPARAM ch, LPARAM message) {
    ch = leps_physical_key(ch, message);
    return ch == 'a' || ch == 'A' || ch == 'd' || ch == 'D' || ch == 'w' || ch == 'W' ||
           ch == 'x' || ch == 'X' || ch == ' ';
}
