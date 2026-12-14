/* ICallback slots 6..26 in metadata order, including both event add/remove pairs. */
static long long leps_callback_token;
static HRESULT STDMETHODCALLTYPE leps_cb_add(void *t, void *d, long long *token) {
    (void)t; (void)d;
    if (!token) return E_POINTER;
    *token = ++leps_callback_token;
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE leps_cb_remove(void *t, long long token) {
    (void)t; (void)token; return S_OK;
}
static HRESULT STDMETHODCALLTYPE leps_cb_unavailable(void *t) {
    (void)t; lg("  ICallback: external service unavailable");
    MessageBoxW(NULL, L"This online service is unavailable in UnFetterWrapper.", HOST_TITLE, MB_OK | MB_ICONINFORMATION);
    return S_OK; /* A failed HRESULT would throw through the native C++/CX caller. */
}
static HRESULT STDMETHODCALLTYPE leps_cb_fb_open(void *t, unsigned char *out) {
    (void)t; if (!out) return E_POINTER; *out = 0; return S_OK;
}
static HRESULT STDMETHODCALLTYPE leps_cb_share(void *t, int level, int points, int pots) {
    (void)level; (void)points; (void)pots; return leps_cb_unavailable(t);
}
static HRESULT STDMETHODCALLTYPE leps_cb_purchase(void *t, int value) {
    lg("  ICallback: purchase unavailable (item %d)", value); return leps_cb_unavailable(t);
}
static HRESULT STDMETHODCALLTYPE leps_cb_scale(void *t, int *out) {
    (void)t; if (!out) return E_POINTER; *out = 100;
    lg("  ICallback.getScaleFactor -> 100"); return S_OK;
}
static HRESULT STDMETHODCALLTYPE leps_cb_price(void *t, int value, HSTRING *out) {
    (void)t; (void)value;
    if (!out) return E_POINTER;
    return pWindowsCreateString(L"", 0, out);
}
static HRESULT STDMETHODCALLTYPE leps_cb_message(void *t, int language) {
    lg("  ICallback: service dialog unavailable (language %d)", language); return leps_cb_unavailable(t);
}
static HRESULT STDMETHODCALLTYPE leps_cb_analytics(void *t, HSTRING category, HSTRING action, HSTRING label, int value) {
    (void)t; (void)category; (void)action; (void)label; (void)value; return S_OK;
}
static const void *cb_vt[] = {
    (void*)cb_QI, (void*)o_AddRef, (void*)o_Release,
    (void*)insp_GetIids, (void*)insp_GetRuntimeClassName, (void*)insp_GetTrustLevel,
    (void*)leps_cb_add, (void*)leps_cb_remove,
    (void*)leps_cb_add, (void*)leps_cb_remove,
    (void*)leps_cb_unavailable, (void*)leps_cb_unavailable, (void*)leps_cb_unavailable,
    (void*)leps_cb_fb_open, (void*)leps_cb_unavailable, (void*)leps_cb_unavailable,
    (void*)leps_cb_share, (void*)leps_cb_purchase, (void*)leps_cb_purchase,
    (void*)leps_cb_scale, (void*)leps_cb_price, (void*)leps_cb_message,
    (void*)leps_cb_unavailable, (void*)leps_cb_unavailable, (void*)leps_cb_message,
    (void*)leps_cb_unavailable, (void*)leps_cb_analytics
};
