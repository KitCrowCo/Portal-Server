// static/js/push.js - turning notifications on or off for this device (a browser push subscription sent to the portal), and saying where this device stands.
// Public: PortalPush.on(btn), PortalPush.off(btn), PortalPush.show(elId). Used by Control Panel > My Notifications.
const PortalPush = (() => {
    const _say = (msg) => { const el = document.getElementById('push-result'); if (el) el.textContent = msg; };
    const _b64 = (s) => { const p = '='.repeat((4 - s.length % 4) % 4), b = atob((s + p).replace(/-/g, '+').replace(/_/g, '/')); return Uint8Array.from(b, c => c.charCodeAt(0)); };
    const _reg = () => navigator.serviceWorker.ready;
    function _why() {   // what this browser lacks, in words; '' when it can take push
        if (!('serviceWorker' in navigator)) return 'This browser cannot run the portal\'s background worker (private window, or an old browser).';
        if (!('PushManager' in window)) return 'This browser does not take push notifications here. On an iPhone or iPad: add the portal to the home screen first and open it from there.';
        if (!window.isSecureContext) return 'Notifications need the portal opened over https (or on localhost).';
        return '';
    }
    async function show(id) {
        const el = document.getElementById(id); if (!el) return;
        const no = _why(); if (no) { el.textContent = 'This device: ' + no; return; }
        const sub = await (await _reg()).pushManager.getSubscription();
        el.textContent = 'This device: ' + (sub ? 'on' : Notification.permission === 'denied' ? 'blocked in this browser\'s site settings (allow notifications for this site there, then Turn on)' : 'off');
    }
    async function on(btn) {
        const no = _why(); if (no) { _say(no); return; }
        if (btn) btn.disabled = true;
        try {
            if (await Notification.requestPermission() !== 'granted') { _say('Not allowed: this browser was told no. Allow notifications for this site in its settings, then press Turn on again.'); return; }
            const key = (await (await fetch('/vapid_public_key')).json()).key;
            const reg = await _reg();
            let sub = await reg.pushManager.getSubscription();
            if (sub && sub.options && sub.options.applicationServerKey && btoa(String.fromCharCode(...new Uint8Array(sub.options.applicationServerKey))) !== btoa(String.fromCharCode(..._b64(key)))) { await sub.unsubscribe(); sub = null; }   // made for older keys of this portal: made again
            sub = sub || await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: _b64(key)});
            const r = await fetch('/push/subscribe', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(sub.toJSON())});
            _say(r.ok ? 'On for this device. Send me a test checks the whole way.' : 'The portal did not take it: ' + r.status + ' ' + await r.text());
        } catch (e) { _say('Could not turn on: ' + e); }
        finally { if (btn) btn.disabled = false; show('push-here'); }
    }
    async function off(btn) {
        const no = _why(); if (no) { _say(no); return; }
        const sub = await (await _reg()).pushManager.getSubscription();
        if (!sub) { _say('Already off for this device.'); return; }
        await fetch('/push/unsubscribe', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({endpoint: sub.endpoint})});
        await sub.unsubscribe();
        _say('Off for this device.');
        show('push-here');
    }
    return {on, off, show};
})();
