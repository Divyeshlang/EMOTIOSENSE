"""
BehavioralMonitor v2
Tracks: typing speed, backspace frequency, idle time,
        app-switch count, session duration, dwell time,
        flight time std, error rate, mouse velocity var.
"""

import time, math, logging, threading
from typing import Dict, Optional, Callable
from collections import deque

logger = logging.getLogger(__name__)

try:
    from pynput import keyboard, mouse
    PYNPUT_OK = True
except ImportError:
    PYNPUT_OK = False
    logger.warning("pynput not found — using simulated data.")


class BehavioralMonitor:
    """Keyboard + mouse behaviour monitor with 9 extracted features."""

    def __init__(self, on_features_updated: Optional[Callable] = None):
        self.on_features_updated = on_features_updated
        self._running = False
        self._lock    = threading.Lock()

        # ── Keystroke raw data ──────────────────────────────────────────────
        self._key_press_times: Dict[str, float] = {}
        self._dwell_times  = deque(maxlen=500)   # ms key held
        self._flight_times = deque(maxlen=500)   # ms between key-up → key-down
        self._last_release: Optional[float] = None

        # Counters
        self._total_keys   = 0
        self._backspaces   = 0          # tracks backspace frequency
        self._error_keys   = 0          # same as backspaces for error rate

        # ── Idle / app-switch ───────────────────────────────────────────────
        self._last_activity: Optional[float]  = None
        self._idle_periods: deque             = deque(maxlen=200)   # seconds
        self._app_switches  = 0               # counted via >2 s gaps
        self._IDLE_THRESHOLD = 2.0            # seconds gap = potential app switch

        # ── Mouse ───────────────────────────────────────────────────────────
        self._mouse_positions = deque(maxlen=300)

        # ── Session ─────────────────────────────────────────────────────────
        self._session_start: Optional[float] = None

        # Listeners
        self._kb_listener    = None
        self._mouse_listener = None
        self._sim_thread     = None

    # ── Public ─────────────────────────────────────────────────────────────

    def start(self):
        if self._running:
            return
        self._running = True
        self._session_start = time.time()
        if PYNPUT_OK:
            self._start_pynput()
        else:
            self._start_simulation()

    def stop(self):
        self._running = False
        for listener in [self._kb_listener, self._mouse_listener]:
            if listener:
                try:
                    listener.stop()
                except Exception:
                    pass

    def get_features(self) -> Dict[str, float]:
        with self._lock:
            import numpy as np
            now = time.time()
            session_min = max((now - self._session_start) / 60, 0.01) if self._session_start else 0.01

            # 1. Typing speed (keys / min)
            typing_speed_kpm = self._total_keys / session_min

            # 2. Backspace frequency (backspaces / total keys)
            backspace_freq = self._backspaces / max(self._total_keys, 1)

            # 3. Idle time total (seconds in this session)
            idle_time_sec = sum(self._idle_periods)

            # 4. App switch count (number of idle gaps > threshold)
            app_switch_count = self._app_switches

            # 5. Session duration (min)
            session_duration_min = session_min

            # 6. Dwell time mean (ms)
            dw = list(self._dwell_times)
            dwell_time_mean = float(np.mean(dw)) if dw else 250.0

            # 7. Flight time std (ms)
            fl = list(self._flight_times)
            flight_time_std = float(np.std(fl)) if len(fl) > 1 else 120.0

            # 8. Error rate
            error_rate = min(1.0, self._error_keys / max(self._total_keys, 1))

            # 9. Mouse velocity variance
            mouse_velocity_var = self._compute_mouse_vel_var()

            return {
                "typing_speed_kpm":    round(typing_speed_kpm, 2),
                "backspace_freq":      round(backspace_freq, 4),
                "idle_time_sec":       round(idle_time_sec, 1),
                "app_switch_count":    app_switch_count,
                "session_duration_min":round(session_duration_min, 2),
                "dwell_time_mean":     round(dwell_time_mean, 2),
                "flight_time_std":     round(flight_time_std, 2),
                "error_rate":          round(error_rate, 4),
                "mouse_velocity_var":  round(mouse_velocity_var, 4),
            }

    def get_session_stats(self) -> Dict:
        now = time.time()
        return {
            "total_keystrokes":    self._total_keys,
            "backspace_count":     self._backspaces,
            "app_switch_count":    self._app_switches,
            "session_duration_min":(now - self._session_start) / 60 if self._session_start else 0,
            "typing_speed_kpm":    self._total_keys / max((now - self._session_start) / 60, 0.01)
                                   if self._session_start else 0,
        }

    def reset_session(self):
        with self._lock:
            self._dwell_times.clear(); self._flight_times.clear()
            self._key_press_times.clear(); self._mouse_positions.clear()
            self._idle_periods.clear()
            self._total_keys = self._backspaces = self._error_keys = self._app_switches = 0
            self._last_release = self._last_activity = None
            self._session_start = time.time()

    # ── pynput ─────────────────────────────────────────────────────────────

    def _start_pynput(self):
        try:
            self._kb_listener = keyboard.Listener(
                on_press=self._on_key_press,
                on_release=self._on_key_release,
                suppress=False,
            )
            self._mouse_listener = mouse.Listener(on_move=self._on_mouse_move)
            self._kb_listener.start()
            self._mouse_listener.start()
        except Exception as e:
            logger.error(f"pynput error: {e} — falling back to simulation.")
            self._start_simulation()

    def _on_key_press(self, key):
        if not self._running:
            return
        now = time.time()
        ks  = str(key)
        with self._lock:
            self._key_press_times[ks] = now
            self._total_keys += 1
            # Detect backspace
            try:
                is_bs = (key == keyboard.Key.backspace)
            except Exception:
                is_bs = False
            if is_bs:
                self._backspaces += 1
                self._error_keys += 1
            # Idle / app-switch detection
            if self._last_activity is not None:
                gap = now - self._last_activity
                if gap >= self._IDLE_THRESHOLD:
                    self._idle_periods.append(gap)
                    self._app_switches += 1
            self._last_activity = now

    def _on_key_release(self, key):
        if not self._running:
            return
        now = time.time()
        ks  = str(key)
        with self._lock:
            if ks in self._key_press_times:
                dwell = (now - self._key_press_times.pop(ks)) * 1000
                self._dwell_times.append(max(10, min(2000, dwell)))
            if self._last_release is not None:
                flight = (now - self._last_release) * 1000
                self._flight_times.append(max(0, min(5000, flight)))
            self._last_release = now

    def _on_mouse_move(self, x, y):
        if not self._running:
            return
        now = time.time()
        with self._lock:
            self._mouse_positions.append((x, y, now))
            if self._last_activity is not None:
                gap = now - self._last_activity
                if gap >= self._IDLE_THRESHOLD:
                    self._idle_periods.append(gap)
                    self._app_switches += 1
            self._last_activity = now

    # ── Simulation ─────────────────────────────────────────────────────────

    def _start_simulation(self):
        import random
        def _sim():
            while self._running:
                time.sleep(0.25 + random.random() * 0.35)
                now = time.time()
                with self._lock:
                    dwell = random.gauss(250, 80)
                    self._dwell_times.append(max(50, dwell))
                    if self._last_release:
                        flight = (now - self._last_release) * 1000
                        self._flight_times.append(abs(flight))
                    self._last_release = now
                    self._total_keys  += 1
                    if random.random() < 0.06:
                        self._backspaces  += 1
                        self._error_keys  += 1
                    if self._last_activity and (now - self._last_activity) > self._IDLE_THRESHOLD:
                        gap = now - self._last_activity
                        self._idle_periods.append(gap)
                        self._app_switches += 1
                    self._last_activity = now
                    self._mouse_positions.append((
                        random.uniform(0, 1920), random.uniform(0, 1080), now
                    ))
        self._sim_thread = threading.Thread(target=_sim, daemon=True)
        self._sim_thread.start()

    # ── Helpers ────────────────────────────────────────────────────────────

    def _compute_mouse_vel_var(self) -> float:
        import numpy as np
        pts = list(self._mouse_positions)
        if len(pts) < 3:
            return 1.2
        vels = []
        for i in range(1, len(pts)):
            x1,y1,t1 = pts[i-1]; x2,y2,t2 = pts[i]
            dt = t2 - t1
            if dt > 0:
                vels.append(math.hypot(x2-x1, y2-y1) / dt)
        return float(np.var(vels)) if vels else 1.2
