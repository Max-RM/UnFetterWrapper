/* WP8 cocos2d-x calls scheduler->update(dt) once before visiting the scene.
 * Only replace the verified scheduler slot in this process. The engine still
 * owns the pause check, scene transitions, and the single render per Draw. */
typedef void (*LepsUpdate)(void *, float);
static LepsUpdate leps_update;
static void *leps_scheduler;
static unsigned leps_steps;

static void leps_tick(void *self, float elapsed) {
    static float ticks = 0.5f;
    if (self != leps_scheduler) { leps_update(self, elapsed); return; }
    /* The director sends zero on resume. Discard loading stalls and avoid
     * replaying input across a suspend or a breakpoint. */
    if (!(elapsed > 0.f && elapsed <= 0.1f)) {
        ticks = 0.5f;
        leps_update(self, 0.f);
        return;
    }
    ticks += elapsed * 60.f;
    while (ticks >= 1.f) {
        ticks -= 1.f;
        leps_update(self, 1.f / 60.f);
        ++leps_steps;
    }
}

static void leps_install_clock(void) {
    HMODULE lib = GetModuleHandleW(L"libcocos2d.dll");
    void *(*director)(void);
    void *(*scheduler)(void *);
    void *owner;
    LepsUpdate *slot;
    DWORD old;
    if (!lib) return;
    director = (void *(*)(void))GetProcAddress(lib, "?sharedDirector@CCDirector@cocos2d@@SAPAV12@XZ");
    scheduler = (void *(*)(void *))GetProcAddress(lib, "?getScheduler@CCDirector@cocos2d@@UAAPAVCCScheduler@2@XZ");
    leps_update = (LepsUpdate)GetProcAddress(lib, "?update@CCScheduler@cocos2d@@UAAXM@Z");
    if (!director || !scheduler || !leps_update || !(owner = director())) return;
    leps_scheduler = scheduler(owner);
    if (!leps_scheduler) return;
    slot = &(*(LepsUpdate **)leps_scheduler)[4];
    if (*slot != leps_update || !VirtualProtect(slot, sizeof(*slot), PAGE_READWRITE, &old)) return;
    *slot = leps_tick;
    VirtualProtect(slot, sizeof(*slot), old, &old);
    lg("  Lep's scheduler 60 Hz");
}
