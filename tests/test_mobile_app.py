from __future__ import annotations

from io import BytesIO
import re
import sys
import time
import types

from fastapi.testclient import TestClient
from PIL import Image
from starlette.websockets import WebSocketDisconnect

from hermes_gemini_live import mobile_app, web_push
from hermes_gemini_live.mobile_app import create_app


LOGIN = "owner@example.com"
HEADERS = {"Tailscale-User-Login": LOGIN}


def client() -> TestClient:
    return TestClient(create_app(allowed_login=LOGIN))


def test_status_reports_web_push_available_with_generated_server_keys(monkeypatch):
    monkeypatch.setattr(mobile_app.config, "status_dict", lambda: {"ok": True})
    response = client().get("/status", headers=HEADERS)
    assert response.json()["push"] is True


def test_mute_and_spoken_welcome_behavior_are_wired_into_the_browser_shell():
    app_script = client().get("/app.js", headers=HEADERS).text
    assert "player?.setMuted(state.muted)" in app_script
    assert "gain.gain.setValueAtTime(muted ? 0 : 1" in app_script
    assert "localStorage.setItem('hermes-live-captions', 'on')" in app_script
    assert "Captions stay on while voice is muted" in app_script
    assert "type: 'text', text: welcomeText" in app_script
    assert "if (!state.muted && socket?.readyState === WebSocket.OPEN)" in app_script


def test_health_reports_ready_for_the_allowed_tailnet_identity():
    response = client().get("/health", headers=HEADERS)

    assert response.status_code == 200
    assert response.json() == {"ok": True, "service": "hermes-gemini-live-mobile"}
    assert response.headers["cache-control"] == "no-store"


def test_remote_request_without_the_allowed_tailnet_identity_is_refused():
    http = client()

    assert http.get("/health").status_code == 403
    assert http.get("/health", headers={"Tailscale-User-Login": "someone@example.com"}).status_code == 403


def test_root_serves_the_installable_mobile_call_surface():
    response = client().get("/", headers=HEADERS)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "Mini Live" in response.text
    assert "Hermes Live" not in response.text
    assert 'id="orb"' in response.text
    assert 'id="presence-canvas"' in response.text
    assert 'id="start-call"' in response.text
    assert 'id="approval-sheet"' in response.text
    assert 'id="lane-select"' in response.text
    assert 'id="captions-call"' in response.text
    assert 'id="live-caption"' in response.text
    assert 'id="view-cycle"' not in response.text
    assert 'id="view-cycle-label"' not in response.text
    assert 'id="view-cycle-next"' not in response.text
    assert 'id="view-orb"' not in response.text
    assert 'id="highlight-stack"' in response.text
    assert 'id="word-stream"' in response.text

    assert 'id="highlight-announcer"' in response.text
    assert 'id="highlight-stack" class="highlight-stack" role="button" tabindex="0" aria-live=' not in response.text
    assert '<section class="stage" aria-live=' not in response.text
    assert 'id="status-surface" class="status-surface"' in response.text
    assert '<div class="status-copy session-status">' not in response.text
    assert 'id="status-label" aria-live="polite"' in response.text
    assert 'id="barge-in"' in response.text
    assert "Barge in" in response.text
    assert ">Interrupt<" not in response.text
    assert "Stable speaker" not in response.text
    assert "Natural barge-in" not in response.text
    assert 'id="sound-cues"' in response.text
    assert 'id="voice-select"' in response.text
    assert 'id="personality-conditioning"' in response.text
    assert 'id="interface-style"' in response.text
    assert '<option value="orb">Orb</option>' in response.text
    assert '<option value="phone">Phone call</option>' in response.text
    assert 'id="phone-call-surface"' in response.text
    assert 'id="phone-lane-label"' in response.text
    assert 'id="phone-lane-timer"' in response.text
    assert 'id="notifications"' in response.text
    assert 'id="drawer-toggle"' in response.text
    assert 'id="settings-drawer"' in response.text
    assert 'id="current-lane"' in response.text
    assert 'class="call-meta"' in response.text
    assert 'id="top-elapsed"' in response.text
    assert 'id="top-lane"' in response.text
    assert 'id="elapsed" class="elapsed sr-only">0:00</span>' in response.text

    assert 'id="top-working-status" class="top-working-status" hidden' in response.text
    assert 'id="top-working-text"' in response.text
    assert response.text.index('id="live-caption"') < response.text.index('id="call-controls"')
    assert 'class="control-icon mute-icon"' in response.text
    assert 'class="control-icon voice-mute-icon"' in response.text

    assert 'class="sigil-lobe' not in response.text
    assert 'class="drawer-control-label"' in response.text
    assert response.text.count('class="drawer-switch-icon"') == 4
    assert '<span class="voice-icon" aria-hidden="true"><i></i><i></i><i></i></span>' in response.text
    assert 'id="barge-state"' in response.text
    assert 'id="sound-state"' in response.text
    assert 'class="app-version"' in response.text
    assert '>v121<' in response.text
    assert 'drawer-hint-chip' not in response.text
    assert '<span class="drawer-hint-label">Settings</span>' not in response.text
    assert 'id="drawer-toggle" class="call-meta"' in response.text
    assert 'id="drawer-dismiss"' in response.text
    assert '<button id="drawer-toggle" class="drawer-hint' not in response.text
    assert 'class="brand"' not in response.text
    assert 'class="topbar-status"' not in response.text
    assert "One-off chat" in response.text
    assert response.text.count(" switch") >= 2
    app_script = client().get("/app.js", headers=HEADERS).text
    assert "url.searchParams.set('call', `${callId}:lane:${conversationScope}`)" in app_script
    assert "const conversationScope = state.selectedLane || 'one-off'" in app_script
    assert "frame.welcome === 'resumed'" in app_script
    assert "Hey, I’m back." in app_script
    assert "Hey, what can we do?" in app_script
    assert "frame.statusText = frame.welcome === 'resumed' ? 'Conversation resumed' : 'Session ready'" in app_script
    assert "const showCaptions = presentation.caption.kind === 'visible'" in app_script
    assert "caption.speaker === 'user' ? 'You' : 'Mini'" in app_script
    assert "elements.captions.querySelector('span:last-child').textContent = 'Captions'" in app_script
    assert "Captions on" not in app_script
    assert "caption.speaker === 'user' ? 'You' : 'Gemini'" not in app_script
    assert "state.displayMode === 'orb' && captions.length > 0" not in app_script
    assert "showToast(welcomeText)" not in app_script
    assert "url.searchParams.set('conversation', callId)" in app_script
    assert 'rel="manifest"' in response.text

    styles = client().get("/styles.css", headers=HEADERS).text
    assert '.word-stream { position: absolute;' in styles
    assert '.word-stream-user { top: 31%;' in styles
    assert '.word-stream-assistant { top: 68%;' in styles
    assert '.word-stream-lane { position: absolute; left: 50%; width: 100%;' in styles
    assert 'top: 68%' in styles
    assert 'translateX(calc(-50% - 22vw))' in styles
    assert 'translateX(calc(-50% - 44vw))' in styles
    assert 'font-size: clamp(24px, 7vw, 38px)' in styles
    assert '.stream-word[data-age="0"] { animation:' not in styles
    assert '@keyframes stream-exit' not in styles
    assert '[data-stream-complete="true"] .stream-word' in styles
    assert '@keyframes stream-finish' in styles
    assert 'height: 100%;' in styles
    assert '#app[data-session="idle"] .session-status { bottom: 62px;' in styles
    assert '#app[data-session="idle"] .status-surface h1' in styles and 'font-size: 15px' in styles
    assert '#app[data-session="idle"] .status-surface p' in styles and 'font-size: 11px' in styles
    assert "ambient-drift" in styles
    assert 'font-family: "Source Serif 4"' in styles
    assert 'font-family: "Inter"' in styles
    assert 'font-family: "JetBrains Mono"' in styles
    assert "url('./fonts/source-serif-4.woff2')" in styles
    assert "url('./fonts/inter.woff2')" in styles
    assert "url('./fonts/jetbrains-mono.woff2')" in styles
    assert "baseFrequency='.38'" in styles
    assert ".end-control .control-icon" in styles
    assert "#app[data-display=\"text\"] .highlight-stack" in styles
    assert '.call-meta' in styles
    assert '.top-toggle input { position: absolute;' in styles
    assert '.drawer-switch-icon {' in styles
    assert '.top-toggle input:checked + .drawer-switch-icon' in styles
    assert '.voice-icon i {' in styles
    assert '.settings-drawer { position: absolute;' in styles and 'text-align: center;' in styles
    assert '.drawer-lane-picker { width: min(88%, 300px);' in styles
    assert '.drawer-lane-picker > span { padding-left: 0;' in styles
    assert '.drawer-lane-picker select {' in styles and 'background-color: rgba(255,255,255,.035)' in styles
    assert '@media (hover: none) and (pointer: coarse)' in styles
    assert 'font-size: 16px' in styles
    assert ".session-status" in styles
    assert 'linear-gradient(155deg, #290803 0%, #130303 47%, #300a05 100%)' in styles
    assert 'filter: blur(44px) saturate(1.72)' in styles

    assert "linear-gradient(to bottom, transparent 0, #000 14%" in styles
    assert "width: min(94vw, 396px)" in styles
    assert ".status-surface { display: grid; min-height: 38px;" in styles

    assert '[data-session="live"][data-voice="assistant"] .orb { filter: saturate(1.32) brightness(1.16);' in styles

    assert "task-orbit-title" not in styles
    assert "translate3d(var(--task-x), var(--task-y), var(--task-z))" in styles
    assert '.task-orbit-layer-back { z-index: 2;' in styles
    assert '.task-orbit-layer-front { z-index: 5;' in styles
    assert '.presence-canvas.ember-organism { z-index: 3;' in styles
    assert "task-orbit-meta" not in styles
    assert "task-halo-arrive" in styles
    assert "task-orbit-complete" in styles
    assert ".task-orbit-text" not in styles
    assert "sigil-bloom" not in styles
    assert "background: transparent" in styles

    assert '.live-caption { position: absolute; z-index: 7;' in styles
    assert 'bottom: calc(max(18px, env(safe-area-inset-bottom)) + 57px)' in styles
    assert 'max-width: 560px' in styles
    assert 'margin: 0 auto' in styles
    assert 'max-height: min(42dvh, 340px)' in styles
    assert 'overflow-y: auto' in styles
    assert 'mask-image: linear-gradient(to bottom' in styles
    assert 'background: linear-gradient(to bottom, rgba(9,5,4,0), rgba(9,5,4,.22) 18%, rgba(9,5,4,.32))' in styles
    assert '.session-status { position: absolute' in styles
    assert ".button-primary { background: rgba(9,6,5,.08)" in styles
    assert '.highlight-speaker::after { content: none;' in styles
    assert '.highlight-item[data-speaker="user"] { padding-right: 28px;' in styles
    assert '.highlight-item[data-speaker="assistant"] { padding-left: 28px;' in styles
    assert '.highlight-item[data-speaker="user"] p { color: rgba(211,139,91,.78);' in styles
    assert '.highlight-item[data-speaker="assistant"] p { color: rgba(240,229,219,.9);' in styles
    assert '[data-display="text"] .session-status { bottom: calc(var(--bottom-reserve) - 34px);' in styles
    assert '[data-display="text"] .status-surface h1 { color: rgba(229,217,207,.38); font-size: 13px;' in styles
    assert 'align-items: center; gap: 10px;' in styles
    assert '#app[data-session="idle"] .session-status { bottom: 62px;' in styles
    assert 'color: rgba(229,217,207,.38)' in styles
    assert 'background: rgba(18,13,11,.28)' in styles
    assert 'backdrop-filter: blur(30px) saturate(1.25)' in styles
    assert '.drawer-lane-picker { width: min(88%, 300px); justify-self: center;' in styles
    assert '.drawer-dismiss { justify-self: center;' in styles
    assert '.call-meta { position: absolute; z-index: 3; top: 24px;' in styles
    assert '[data-display="text"] .status-surface h1 { color: rgba(229,217,207,.38); font-size: 13px;' in styles
    assert '[data-working="true"] .session-status { bottom: calc(var(--bottom-reserve) - 82px);' in styles
    assert '[data-working="true"] .status-surface h1' in styles
    assert '#app[data-session="live"][data-working="false"] .status-surface h1' in styles
    assert '[data-working="true"] .elapsed { display: none;' in styles
    assert '.top-working-status { position: absolute;' in styles
    assert '.top-working-spinner { width: 10px;' in styles
    assert '.orb-status {' not in styles
    assert '.session-status { position: absolute; width: 1px; height: 1px;' in styles
    assert '[data-display="orb"][data-working="true"] .session-status h1 { visibility: hidden;' in styles
    assert '.control-icon { display: inline-flex;' in styles
    assert '.mute-icon { transform: translateY(-.25px);' in styles
    assert '.voice-mute-icon { transform: translateX(.75px);' in styles
    assert '.round-control { display: flex;' in styles and 'background: rgba(9,6,5,.015)' in styles
    assert '.round-control .control-label { white-space: nowrap;' in styles
    assert '.end-control { border-color: rgba(207,101,85,.06);' in styles
    assert 'animation: task-label-breathe 2.8s ease-in-out infinite;' in styles
    assert 'animation: task-dot-pulse 1.7s ease-in-out infinite;' in styles
    assert 'animation: task-text-drift 2.8s ease-in-out infinite;' not in styles
    assert '@keyframes task-dot-pulse' in styles


    app = client().get("/app.js", headers=HEADERS).text
    assert "elements.highlightStack.setAttribute('role', state.highlights.length ? 'list' : 'button')" in app
    assert "createPresenceRenderer" in app
    assert "naturalSpeechGate(naturalGate" in app
    assert "item.setAttribute('role', 'listitem')" in app
    assert "elements.highlightStack.setAttribute('tabindex', state.highlights.length ? '-1' : '0')" in app
    assert "setText(elements.topElapsed" in app
    assert "const presentation = presentationState(state)" in app
    assert "elements.app.dataset.voice = presentation.presence" in app
    assert "const captions = presentation.caption.lines" in app
    assert "const showCaptions = presentation.caption.kind === 'visible'" in app
    assert "elements.approvalSheet.hidden = !presentation.controlAvailability.approval" in app
    assert "setText(elements.statusLabel, status.label)" in app
    assert "elements.topWorkingStatus.hidden = presentation.work.kind !== 'active'" in app
    assert "setText(elements.topWorkingText, presentation.work.copy)" in app
    assert "state.captionsEnabled ? state.captions : []" not in app
    assert "elements.approvalSheet.hidden = !approval" not in app
    assert "presentation.work.kind === 'active' ? workingLine" not in app
    assert "setText(elements.topLane" in app
    assert "setText(elements.bargeState, state.duplexMode === 'natural' ? 'Barging' : 'Stable')" in app
    assert "setText(elements.soundState, state.soundCues ? 'Sound on' : 'Muted')" in app
    assert "elements.captions.hidden = state.displayMode !== 'orb'" in app
    assert "item.dataset.speaker = highlight.speaker" in app
    assert "marker.textContent = highlight.speaker === 'assistant' ? 'M' : highlight.speaker === 'user' ? 'Y' : ''" in app
    assert "Listening for the shape of the conversation" not in app
    assert "document.addEventListener('pointerdown'" in app
    assert "elements.drawerDismiss.addEventListener('click'" in app
    assert "updateViaCache: 'none'" in app
    assert "registration.update()" in app
    assert "navigator.serviceWorker.addEventListener('controllerchange'" in app
    assert "function applyPendingWorkerRefresh" in app
    assert "pendingWorkerRefresh = true" in app
    assert "if (['starting', 'live', 'reconnecting'].includes(state.session)) return" in app
    assert "elements.liveCaption.replaceChildren()" in app
    assert "streamWords: []" in app
    assert "streamSources: { user: '', assistant: '' }" in app
    assert "elements.wordStream.replaceChildren" in app
    assert "if (frame.type === 'turn_complete') restartCaptionFade()" in app
    assert "function restartCaptionFade ()" in app
    assert "captionTimer = window.setTimeout(() => dispatch({ type: 'caption_clear' }), 6200)" in app
    assert "if (frame.type === 'in_text' || frame.type === 'out_text')" in app
    assert "window.clearTimeout(captionTimer)" in app
    assert "Notification.requestPermission()" in app
    assert "document.visibilityState === 'visible'" in app
    assert "registration.showNotification" in app
    assert "try {" in app and "catch {}" in app
    assert "'Notification' in window" in app
    assert "navigator.wakeLock.request('screen')" in app
    assert "document.visibilityState !== 'visible'" in app
    assert "function releaseWakeLock" in app
    assert "syncWakeLock()" in app
    assert "state = reduceFrame(state, frame)\n  player?.setMuted(state.muted)\n  syncWakeLock()" in app
    assert "void requestWakeLock()" in app
    assert "releaseWakeLock()" in app
    assert "window.addEventListener('pagehide', handlePageHide)" in app
    assert "window.addEventListener('pageshow', handlePageShow)" in app


def test_manifest_is_scoped_as_a_standalone_ios_pwa():
    response = client().get("/manifest.webmanifest", headers=HEADERS)

    assert response.status_code == 200
    manifest = response.json()
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "./"
    assert manifest["scope"] == "./"
    assert manifest["theme_color"] == "#050403"
    assert manifest["name"] == "Mini Live"
    assert manifest["short_name"] == "Mini Live"
    assert {icon["sizes"] for icon in manifest["icons"]} >= {"192x192", "512x512"}
    assert client().get("/favicon.ico", headers=HEADERS).headers["content-type"].startswith("image/png")


def test_pwa_icon_is_the_mini_live_orb_without_a_letter_mark():
    for size in (192, 512):
        response = client().get(f"/icons/icon-{size}.png", headers=HEADERS)
        image = Image.open(BytesIO(response.content)).convert("RGB")
        assert image.size == (size, size)
        center = image.getpixel((size // 2, size // 2))
        upper_center = image.getpixel((size // 2, size // 3))
        assert isinstance(center, tuple)
        assert isinstance(upper_center, tuple)
        assert center[0] > center[1] > center[2]
        assert sum(center) > sum(upper_center)


def test_pwa_icon_matches_the_faceted_webgl_planet_and_uses_versioned_ios_url():
    page = client().get("/", headers=HEADERS).text
    assert 'rel="apple-touch-icon" href="./icons/mini-live-planet-v74-192.png"' in page
    assert 'rel="icon" type="image/png" href="./icons/mini-live-planet-v74-192.png"' in page
    for size in (192, 512):
        response = client().get(f"/icons/mini-live-planet-v74-{size}.png", headers=HEADERS)
        assert response.status_code == 200
        image = Image.open(BytesIO(response.content)).convert("RGB")
        assert image.size == (size, size)
        colors = image.resize((48, 48)).getcolors(maxcolors=48 * 48)
        assert colors is not None and len(colors) > 16
        center = image.getpixel((size // 2, size // 2))
        assert center[0] > center[1] > center[2]


def test_webgl_presence_boots_before_optional_task_surfaces_and_status_is_unified_at_bottom():
    page = client().get("/", headers=HEADERS).text
    app = client().get("/app.js", headers=HEADERS).text
    styles = client().get("/styles.css", headers=HEADERS).text

    assert 'id="presence-canvas" class="presence-canvas ember-organism"' in page
    assert "taskRings: document.querySelector('#task-rings')" in app
    assert "taskEmbers: document.querySelector('#task-embers')" not in app
    assert page.index('id="status-surface"') < page.index('id="start-panel"')
    assert 'class="status-copy orb-status"' not in page
    assert ".status-surface {" in styles
    assert ".bottom-stack {" in styles


def test_service_worker_never_caches_api_or_relay_traffic():
    response = client().get("/sw.js", headers=HEADERS)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert "request.url.includes('/relay')" in response.text
    assert "request.url.includes('/api/')" in response.text
    assert "request.url.includes('/status')" in response.text
    assert "request.url.includes('/lanes')" in response.text
    assert "cache: 'no-store'" in response.text
    assert "notificationclick" in response.text
    assert "clients.matchAll" in response.text
    assert "const data = event.notification.data || {}" in response.text
    assert "data.url || './'" in response.text
    assert client().get("/state.mjs", headers=HEADERS).headers["content-type"].startswith("application/javascript")


def test_service_worker_uses_actionable_payload_title_for_ride_notifications():
    worker = client().get("/sw.js", headers=HEADERS).text

    assert "data.title || 'Mini wants to talk'" in worker
    assert "message.title" in worker
    assert "showNotification(message.title" in worker


def test_notification_return_module_is_served_as_a_real_javascript_asset():
    response = client().get("/notification-return.mjs", headers=HEADERS)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/javascript")
    assert response.headers["cache-control"] == "no-store"
    assert "export function consumeNotificationEvent" in response.text


def test_every_local_module_imported_by_the_browser_is_served():
    app = client().get("/app.js", headers=HEADERS).text
    imports = re.findall(r"from ['\"]\./([^'\"]+)['\"]", app)
    assert imports
    for asset in imports:
        response = client().get(f"/{asset}", headers=HEADERS)
        assert response.status_code == 200, asset
        assert response.headers["content-type"].startswith("application/javascript"), asset


def test_notification_tap_restores_source_lane_without_authorizing_actions():
    page = client().get("/", headers=HEADERS).text
    app = client().get("/app.js", headers=HEADERS).text
    worker = client().get("/sw.js", headers=HEADERS).text

    assert 'id="queued-announcement"' in page
    assert "notificationEventFromFrame({ ...frame, announcement })" in app
    assert "navigator.serviceWorker.addEventListener('message', handleServiceWorkerMessage)" in app
    assert "consumeNotificationEvent(message" in app
    assert "applyNotificationOpen({ ...event, text: safePreview(event.text) }" in app
    assert "elements.queuedAnnouncement" in app
    assert "document.visibilityState !== 'visible'" in app
    assert "audioInteractionEstablished" in app
    assert "type: 'text', text: announcementPrompt(announcement.text)" in app
    assert "choice: 'approve'" not in worker
    assert "type: 'approval'" not in worker
    assert "sourceLane" in worker
    assert "existing.postMessage(message)" in worker
    assert "clients.openWindow(target.href)" in worker
    assert "target.searchParams.set('notification', eventId)" in worker
    assert "persistNotificationOpen(message)" in worker
    assert "requestNotificationOpen(String(event.data.id || ''))" in worker
    assert "cache.put(eventRequest(eventId)" in worker
    assert "ack-notification-open" in worker
    assert "ackNotificationOpen(String(event.data.id || ''))" in worker
    assert "event.source?.postMessage(message)" in worker
    assert "navigator.serviceWorker.addEventListener('message', handleServiceWorkerMessage)" in app
    assert "ack-notification-open" in app
    assert app.index("navigator.serviceWorker.addEventListener('message', handleServiceWorkerMessage)") < app.index("void boot()")
    assert "applyNotificationOpen({ ...event, text: safePreview(event.text) }" in app
    assert app.index("switchLane,") < app.index("assignAnnouncement (announcement)")
    assert "announcement" not in worker[worker.index("target.searchParams.set"):worker.index("clients.openWindow")]
    assert "request-notification-open" in app


def test_notification_display_contract_keeps_hidden_gate_and_test_bypass():
    app = client().get("/app.js", headers=HEADERS).text

    assert "(!allowVisible && document.visibilityState === 'visible')" in app

    assert "function triggerProactiveNotification" in app
    assert "elements.testNotification.addEventListener('click', triggerProactiveNotification)" in app
    assert "registration.pushManager.subscribe" in app
    assert "fetch('./push/subscriptions'" in app
    assert "fetch('./push/test', { method: 'POST' })" in app
    assert "Close Mini Live — server push arrives in 2 seconds." in app
    assert "const announcement = safePreview(copy.body)" in app
    assert "notificationCopy({" in app


def test_swim_lane_picker_centers_closed_value_and_native_options():
    css = client().get("/styles.css", headers=HEADERS).text
    assert ".drawer-lane-picker select {" in css
    assert "text-align: center; text-align-last: center;" in css
    assert ".drawer-lane-picker select option { text-align: center; }" in css


def test_web_push_subscription_and_proactive_test_routes(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    sent = []
    app = mobile_app.create_app(
        allowed_login="magnus@example.com",
        push_sender=lambda subscription, payload: sent.append((subscription, payload)) or True,
    )
    test_client = TestClient(app)
    subscription = {
        "endpoint": "https://push.example.test/send/abc",
        "keys": {"p256dh": "public-key", "auth": "auth-secret"},
    }

    headers = {"Tailscale-User-Login": "magnus@example.com"}
    public_key = test_client.get("/push/public-key", headers=headers)
    assert public_key.status_code == 200
    assert public_key.json()["enabled"] is True
    assert public_key.json()["publicKey"]

    registered = test_client.post("/push/subscriptions", json=subscription, headers=headers)
    assert registered.status_code == 200
    assert registered.json()["registered"] is True

    scheduled = test_client.post("/push/test", headers=headers)
    assert scheduled.status_code == 202
    assert scheduled.json()["scheduled"] is True

    deadline = time.time() + 4
    while not sent and time.time() < deadline:
        time.sleep(0.05)
    assert len(sent) == 1
    assert sent[0][1]["sourceLane"] in {"personal-assistant", "health-wellbeing", "garage-r129"}
    assert sent[0][1]["announcement"]


def test_default_web_push_sender_passes_a_pem_private_key_to_pywebpush(tmp_path, monkeypatch):
    captured = {}
    fake_module = types.SimpleNamespace(
        WebPushException=RuntimeError,
        webpush=lambda **kwargs: captured.update(kwargs),
    )
    monkeypatch.setitem(sys.modules, "pywebpush", fake_module)
    store = web_push.WebPushStore(tmp_path / "push.sqlite3")
    subscription = {
        "endpoint": "https://push.example.test/send/abc",
        "keys": {"p256dh": "public-key", "auth": "auth-secret"},
    }

    assert store._send_web_push(subscription, {"announcement": "Hello"}) is True
    assert isinstance(captured["vapid_private_key"], str)
    assert "PRIVATE KEY" not in captured["vapid_private_key"]
    assert len(captured["vapid_private_key"]) > 40


def test_ride_brief_fonts_are_self_hosted_with_correct_content_types():
    for path in (
        "/fonts/source-serif-4.woff2",
        "/fonts/inter.woff2",
        "/fonts/jetbrains-mono.woff2",
    ):
        response = client().get(path, headers=HEADERS)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("font/woff2")
        assert response.headers["cache-control"] == "no-store"


def test_status_reports_readiness_without_exposing_key_material(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "private-test-key-1234")

    response = client().get("/status", headers=HEADERS)

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert "private-test-key" not in response.text


def test_lanes_endpoint_returns_only_safe_selector_metadata(monkeypatch):
    monkeypatch.setattr(mobile_app.lanes, "list_lanes", lambda: [{
        "id": "garage-r129", "name": "Garage — R129",
    }])

    response = client().get("/lanes", headers=HEADERS)

    assert response.status_code == 200
    assert response.json() == {"lanes": [{
        "id": "garage-r129", "name": "Garage — R129",
    }]}
    assert "instructions" not in response.text
    assert "thread_id" not in response.text
    assert "skill" not in response.text


def test_lanes_endpoint_accepts_a_registered_android_device_bearer_token(tmp_path, monkeypatch):
    import hashlib
    import json

    token = "paired-device-secret"
    state = tmp_path / "android_assist"
    state.mkdir()
    (state / "devices.json").write_text(json.dumps({
        hashlib.sha256(token.encode()).hexdigest(): {"name": "HermesFold", "created": 1},
    }))
    monkeypatch.setattr(mobile_app, "_registered_device", lambda headers: True)
    monkeypatch.setattr(mobile_app.lanes, "list_lanes", lambda: [{"id": "garage-r129", "name": "Garage — R129"}])

    response = TestClient(create_app(allowed_login=LOGIN)).get(
        "/lanes", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert response.json() == {"lanes": [{"id": "garage-r129", "name": "Garage — R129"}]}


def test_lanes_endpoint_refuses_an_unknown_android_device_bearer_token(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))

    response = client().get("/lanes", headers={"Authorization": "Bearer unknown"})

    assert response.status_code == 403


def test_relay_refuses_a_remote_identity_other_than_the_allowlisted_user():
    with client() as http:
        try:
            with http.websocket_connect(
                "/relay", headers={"Tailscale-User-Login": "someone@example.com"}
            ):
                raise AssertionError("unauthorized websocket was accepted")
        except WebSocketDisconnect as exc:
            assert exc.code == 4403


def test_relay_accepts_a_registered_android_device_bearer_token(tmp_path, monkeypatch):
    import hashlib
    import json

    token = "paired-device-secret"
    state = tmp_path / "android_assist"
    state.mkdir()
    (state / "devices.json").write_text(json.dumps({
        hashlib.sha256(token.encode()).hexdigest(): {"name": "HermesFold", "created": 1},
    }))
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    seen = {}

    async def fake_relay(ws, **kwargs):
        seen["accepted"] = True
        await ws.send_json({"type": "ready"})

    monkeypatch.setattr(mobile_app.relay, "run_relay", fake_relay)
    with client() as http:
        with http.websocket_connect(
            "/relay", headers={"Authorization": f"Bearer {token}"}
        ) as ws:
            assert ws.receive_json() == {"type": "ready"}
    assert seen["accepted"] is True


def test_relay_refuses_an_unknown_android_device_bearer_token(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    with client() as http:
        try:
            with http.websocket_connect(
                "/relay", headers={"Authorization": "Bearer not-paired"}
            ):
                raise AssertionError("unknown device token was accepted")
        except WebSocketDisconnect as exc:
            assert exc.code == 4403


def test_relay_accepts_the_allowlisted_tailnet_user_and_runs_the_existing_relay(monkeypatch):
    seen = {}

    class Lane:
        id = "garage-r129"

    async def fake_relay(ws, session_key=None, profile=None, voice_lane=None, personality_enabled=True, **kwargs):
        seen["lane"] = voice_lane
        seen["personality_enabled"] = personality_enabled
        await ws.send_json({"type": "ready", "lane": voice_lane.id})

    monkeypatch.setattr(mobile_app.relay, "run_relay", fake_relay)
    monkeypatch.setattr(mobile_app.lanes, "resolve_lane", lambda lane_id: Lane() if lane_id == "garage-r129" else None)

    with client() as http:
        with http.websocket_connect("/relay?lane=garage-r129&personality=off", headers=HEADERS) as ws:
            assert ws.receive_json() == {"type": "ready", "lane": "garage-r129"}
    assert seen["lane"].id == "garage-r129"
    assert seen["personality_enabled"] is False


def test_relay_without_a_lane_opens_a_regular_context_free_conversation(monkeypatch):
    seen = {}

    async def fake_relay(ws, session_key=None, profile=None, voice_lane=None, **kwargs):
        seen["lane"] = voice_lane
        await ws.send_json({"type": "ready"})

    monkeypatch.setattr(mobile_app.relay, "run_relay", fake_relay)
    monkeypatch.setattr(
        mobile_app.lanes,
        "resolve_lane",
        lambda lane_id: (_ for _ in ()).throw(AssertionError("missing lane must not be resolved")),
    )

    with client() as http:
        with http.websocket_connect("/relay", headers=HEADERS) as ws:
            assert ws.receive_json() == {"type": "ready"}
    assert seen["lane"] is None


def test_relay_rejects_an_unknown_lane_before_opening_gemini(monkeypatch):
    monkeypatch.setattr(mobile_app.lanes, "resolve_lane", lambda lane_id: None)

    with client() as http:
        try:
            with http.websocket_connect("/relay?lane=missing", headers=HEADERS):
                raise AssertionError("unknown lane was accepted")
        except WebSocketDisconnect as exc:
            assert exc.code == 4404
