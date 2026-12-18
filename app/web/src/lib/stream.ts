/**
 * Live event stream (SSE) and recorded replay player.
 * Both work on the same ConsoleEvent schema so a page can render either with one view.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ConsoleEvent } from "./api";

const enc = encodeURIComponent;

/* ------------------------------------------------------------------ */
/* useEventStream                                                      */
/* ------------------------------------------------------------------ */

export type StreamStatus = "idle" | "connecting" | "open" | "reconnecting" | "done" | "error";

export interface EventStreamState {
  events: ConsoleEvent[];
  status: StreamStatus;
  /** Last error message (transport or an `error` event). */
  error: string | null;
  /** The `done` event when it arrived. */
  done: Extract<ConsoleEvent, { type: "done" }> | null;
  /** Number of times the connection dropped before `done` and the browser reconnected. */
  reconnects: number;
  /** Close the connection early. */
  close: () => void;
}

/**
 * Identity of an event for de-duplication. The server re-sends the whole events file from the start on
 * every new connection, so after a reconnect the already-seen events arrive again with the same fields.
 */
export function eventKey(e: ConsoleEvent): string {
  const r = e as unknown as Record<string, unknown>;
  return [
    e.type,
    r.stage ?? "",
    r.status ?? "",
    r.offset_ms ?? "",
    r.attempt_id ?? "",
    r.update === true ? "u" : "",
    e.t ?? "",
    r.message ?? "",
  ].join("|");
}

/**
 * Subscribe to GET /api/audit/{runId}/events. Pass undefined to stay idle.
 * The connection closes itself after the `done` event. EventSource reconnects on its own after a drop;
 * while it does, the status is "reconnecting" and the replayed events are de-duplicated (catch-up).
 * A connection the browser gives up on before `done` is status "error"; it is never read as a run result.
 */
export function useEventStream(runId: string | undefined | null): EventStreamState {
  const [events, setEvents] = useState<ConsoleEvent[]>([]);
  const [status, setStatus] = useState<StreamStatus>("idle");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<EventStreamState["done"]>(null);
  const [reconnects, setReconnects] = useState(0);
  const esRef = useRef<EventSource | null>(null);

  const close = useCallback(() => {
    esRef.current?.close();
    esRef.current = null;
  }, []);

  useEffect(() => {
    setEvents([]);
    setError(null);
    setDone(null);
    setReconnects(0);
    if (!runId) {
      setStatus("idle");
      return;
    }
    setStatus("connecting");
    const es = new EventSource(`/api/audit/${enc(runId)}/events`);
    esRef.current = es;
    let finished = false;
    let wasOpen = false;
    const seen = new Set<string>();

    es.onopen = () => {
      wasOpen = true;
      setStatus((s) => (s === "done" ? s : "open"));
    };
    es.onmessage = (msg) => {
      let ev: ConsoleEvent;
      try {
        ev = JSON.parse(msg.data) as ConsoleEvent;
      } catch {
        return;
      }
      const key = eventKey(ev);
      if (seen.has(key)) return;
      seen.add(key);
      setEvents((prev) => [...prev, ev]);
      if (ev.type === "error") setError(ev.message);
      if (ev.type === "done") {
        finished = true;
        setDone(ev);
        setStatus("done");
        es.close();
      }
    };
    es.onerror = () => {
      if (finished) return;
      // EventSource retries on its own while CONNECTING; CLOSED means it gave up.
      if (es.readyState === EventSource.CLOSED) {
        setStatus("error");
        setError((e) => e ?? "The event stream closed before the run reported completion.");
      } else if (wasOpen) {
        wasOpen = false;
        setReconnects((n) => n + 1);
        setStatus("reconnecting");
      } else {
        setStatus((s) => (s === "reconnecting" ? s : "connecting"));
      }
    };
    return () => {
      es.close();
      if (esRef.current === es) esRef.current = null;
    };
  }, [runId]);

  return { events, status, error, done, reconnects, close };
}

/* ------------------------------------------------------------------ */
/* useReplayPlayer                                                     */
/* ------------------------------------------------------------------ */

export type ReplaySpeed = 1 | 2 | 4;

export interface ReplayPlayer {
  /** Events whose original offset has been reached. */
  visible: ConsoleEvent[];
  /** Index of the next event to emit (== visible.length). */
  position: number;
  playing: boolean;
  speed: ReplaySpeed;
  /** Virtual clock (ms since run start, at original pace). */
  elapsedMs: number;
  /** Offset of the last event (ms since run start). */
  totalMs: number;
  /** Per-event offsets in ms from the run start (same order as input). */
  offsets: number[];
  finished: boolean;
  play: () => void;
  pause: () => void;
  toggle: () => void;
  restart: () => void;
  setSpeed: (s: ReplaySpeed) => void;
  /** Jump to a virtual time (ms). */
  seek: (ms: number) => void;
}

export interface ReplayOptions {
  /** Start playing as soon as events are available. Default false. */
  autoPlay?: boolean;
}

/**
 * Per-event offsets (ms from run start): `offset_ms` when recorded, else the ISO `t` relative to the
 * first event. Monotonic: an event without a usable time inherits its predecessor's offset.
 */
function toOffsets(events: ConsoleEvent[]): number[] {
  const ts = events.map((e) => Date.parse(e.t));
  const first = ts.find((t) => Number.isFinite(t));
  let last = 0;
  return events.map((e, i) => {
    const o = typeof e.offset_ms === "number" ? e.offset_ms : first !== undefined && Number.isFinite(ts[i]) ? ts[i] - first : null;
    if (o !== null) last = Math.max(last, o);
    return last;
  });
}

/**
 * Play recorded events with their original relative timing (scaled by speed).
 * Works on the output of GET /api/runs/{id}/replay.
 */
export function useReplayPlayer(events: ConsoleEvent[] | undefined, opts: ReplayOptions = {}): ReplayPlayer {
  const list = useMemo(() => events ?? [], [events]);
  const offsets = useMemo(() => toOffsets(list), [list]);
  const totalMs = offsets.length ? offsets[offsets.length - 1] : 0;

  const [elapsedMs, setElapsedMs] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeedState] = useState<ReplaySpeed>(1);
  // Nothing is visible until playback starts (or the user seeks).
  const [started, setStarted] = useState(false);

  // Wall-clock anchor: virtual = baseVirtual + (now - baseWall) * speed
  const anchor = useRef({ wall: 0, virtual: 0 });
  const raf = useRef<number | null>(null);

  const stopLoop = () => {
    if (raf.current !== null) cancelAnimationFrame(raf.current);
    raf.current = null;
  };

  // Reset whenever a new event list arrives.
  useEffect(() => {
    stopLoop();
    setElapsedMs(0);
    anchor.current = { wall: performance.now(), virtual: 0 };
    const auto = !!opts.autoPlay && list.length > 0;
    setStarted(auto);
    setPlaying(auto);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [list]);

  useEffect(() => {
    if (!playing) {
      stopLoop();
      return;
    }
    anchor.current = { wall: performance.now(), virtual: anchor.current.virtual };
    const tick = () => {
      const v = anchor.current.virtual + (performance.now() - anchor.current.wall) * speed;
      if (v >= totalMs) {
        anchor.current = { wall: performance.now(), virtual: totalMs };
        setElapsedMs(totalMs);
        setPlaying(false);
        raf.current = null;
        return;
      }
      setElapsedMs(v);
      raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return stopLoop;
  }, [playing, speed, totalMs]);

  // Keep the anchor's virtual time in sync when paused (so resume continues from here).
  useEffect(() => {
    if (!playing) anchor.current = { wall: performance.now(), virtual: elapsedMs };
  }, [elapsedMs, playing]);

  const position = useMemo(() => {
    let n = 0;
    while (n < offsets.length && offsets[n] <= elapsedMs) n++;
    return started ? n : 0;
  }, [offsets, elapsedMs, started]);

  const visible = useMemo(() => list.slice(0, position), [list, position]);
  const finished = list.length > 0 && position >= list.length && !playing;

  const play = useCallback(() => {
    if (list.length === 0) return;
    if (elapsedMs >= totalMs && position >= list.length) {
      anchor.current = { wall: performance.now(), virtual: 0 };
      setElapsedMs(0);
    }
    setStarted(true);
    setPlaying(true);
  }, [list.length, elapsedMs, totalMs, position]);

  const pause = useCallback(() => {
    anchor.current = {
      wall: performance.now(),
      virtual: anchor.current.virtual + (performance.now() - anchor.current.wall) * speed,
    };
    setPlaying(false);
  }, [speed]);

  const restart = useCallback(() => {
    anchor.current = { wall: performance.now(), virtual: 0 };
    setElapsedMs(0);
    setStarted(list.length > 0);
    setPlaying(list.length > 0);
  }, [list.length]);

  const setSpeed = useCallback(
    (s: ReplaySpeed) => {
      // Re-anchor so the speed change applies from the current virtual time.
      const now = performance.now();
      anchor.current = {
        wall: now,
        virtual: playing ? anchor.current.virtual + (now - anchor.current.wall) * speed : anchor.current.virtual,
      };
      setSpeedState(s);
    },
    [playing, speed],
  );

  const seek = useCallback(
    (ms: number) => {
      const v = Math.max(0, Math.min(totalMs, ms));
      anchor.current = { wall: performance.now(), virtual: v };
      setStarted(true);
      setElapsedMs(v);
    },
    [totalMs],
  );

  const toggle = useCallback(() => (playing ? pause() : play()), [playing, pause, play]);

  return {
    visible,
    position,
    playing,
    speed,
    elapsedMs,
    totalMs,
    offsets,
    finished,
    play,
    pause,
    toggle,
    restart,
    setSpeed,
    seek,
  };
}
