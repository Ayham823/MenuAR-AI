import { useEffect, useRef, useState } from "react";
import type { GuidanceChannel, GuidanceCommand } from "../../contracts/services";
import type { GuidanceConnection, GuidanceEvent, Id } from "../../contracts/types";
import { useServices } from "../../services";

/** Holds the latest guidance event. Late events from a dropped connection are ignored. */
export function useGuidance(sessionId: Id, active: boolean) {
  const { guidance } = useServices(), channel = useRef<GuidanceChannel>(null), [event, setEvent] = useState<GuidanceEvent | null>(null), [connection, setConnection] = useState<GuidanceConnection>("connecting");
  useEffect(() => {
    if (!active) return;
    let live = true, last = 0;
    channel.current = guidance.connect(sessionId, {
      event: (next) => { if (live && next.sequence > last) { last = next.sequence; setEvent(next); } },
      connection: (state) => { if (live) setConnection(state); },
    });
    return () => { live = false; channel.current?.close(); channel.current = null; };
  }, [guidance, sessionId, active]);
  return { event, connection, send: (command: GuidanceCommand) => channel.current?.send(command) };
}
