/**
 * Frontend for CEC Volume OSD.
 *
 * Shows a floating volume bar when volume changes are detected via HDMI-CEC.
 * Uses routerHook.addGlobalComponent() to render inside Steam's React tree.
 *
 * Two-phase display:
 *   1. cec_volume_pending  -> glowing icon (REPORT_AUDIO_STATUS seen on bus)
 *   2. cec_volume_update   -> actual volume (block fully parsed)
 */
import {
  ButtonItem,
  PanelSection,
  PanelSectionRow,
  staticClasses
} from "@decky/ui";
import {
  addEventListener,
  removeEventListener,
  callable,
  definePlugin,
  routerHook,
} from "@decky/api"
import { useState, useEffect, useRef } from "react";
import { FaVolumeUp } from "react-icons/fa";

const getCurrentVolume = callable<[], boolean>("get_current_volume");

const volumeBus = new EventTarget();

interface VolumeDetail {
  volume: number;
  muted: boolean;
}

const GLOW_KEYFRAMES = `
@keyframes cec-glow {
  0%, 100% { filter: drop-shadow(0 0 3px rgba(100,180,255,0.3)); opacity: 0.7; }
  50%      { filter: drop-shadow(0 0 14px rgba(100,180,255,1));   opacity: 1;   }
}
`;

function VolumeOverlay() {
  const [volume, setVolume] = useState<number | null>(null);
  const [muted, setMuted] = useState(false);
  const [visible, setVisible] = useState(false);
  const [pending, setPending] = useState(false);
  const hideTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // inject keyframes once
  useEffect(() => {
    const s = document.createElement("style");
    s.textContent = GLOW_KEYFRAMES;
    document.head.appendChild(s);
    return () => { document.head.removeChild(s); };
  }, []);

  // listen for pending (glow) and update (confirm)
  useEffect(() => {
    const onPending = () => {
      setPending(true);
      setVisible(true);
      if (hideTimer.current) clearTimeout(hideTimer.current);
    };
    const onUpdate = (e: Event) => {
      const { volume, muted } = (e as CustomEvent<VolumeDetail>).detail;
      setVolume(volume);
      setMuted(muted);
      setPending(false);
      setVisible(true);
      if (hideTimer.current) clearTimeout(hideTimer.current);
      hideTimer.current = setTimeout(() => setVisible(false), 1200);
    };
    volumeBus.addEventListener("pending", onPending);
    volumeBus.addEventListener("update", onUpdate);
    return () => {
      volumeBus.removeEventListener("pending", onPending);
      volumeBus.removeEventListener("update", onUpdate);
      if (hideTimer.current) clearTimeout(hideTimer.current);
    };
  }, []);

  if (!visible && volume === null) return null;

  const pct = muted ? 0 : (volume ?? 0);

  return (
    <div style={{
      position: "fixed",
      top: "24px",
      left: "50%",
      transform: "translateX(-50%)",
      zIndex: 2147483647,
      display: "flex",
      flexDirection: "column",
      alignItems: "center",
      gap: "6px",
      padding: "10px 24px",
      borderRadius: "12px",
      background: "rgba(0,0,0,0.75)",
      backdropFilter: "blur(8px)",
      WebkitBackdropFilter: "blur(8px)",
      opacity: visible ? 1 : 0,
      transition: "opacity 0.15s ease-in-out",
      pointerEvents: "none",
      fontFamily: "Motiva Sans, Arial, Helvetica, sans-serif",
      minWidth: "200px",
    } as React.CSSProperties}>
      <div style={{
        display: "flex",
        alignItems: "center",
        gap: "8px",
      }}>
        <FaVolumeUp
          size={16}
          color="#fff"
          style={{
            animation: pending
              ? "cec-glow 0.7s ease-in-out infinite"
              : "none",
          }}
        />
        <span style={{
          color: "#fff",
          fontSize: "14px",
          fontWeight: 500,
          letterSpacing: "0.3px",
        }}>
          {muted ? "Muted" : pending && volume === null
            ? "Adjusting..."
            : `Volume  ${volume}%`}
        </span>
      </div>
      <div style={{
        width: "180px",
        height: "5px",
        borderRadius: "3px",
        background: "rgba(255,255,255,0.2)",
        overflow: "hidden",
      }}>
        <div style={{
          height: "100%",
          width: `${pct}%`,
          borderRadius: "3px",
          background: pending ? "rgba(100,180,255,0.85)" : "#fff",
          transition: "width 0.1s ease-out, background 0.2s ease",
        }} />
      </div>
    </div>
  );
}

function Content() {
  const [volume, setVolume] = useState<number | null>(null);
  const [muted, setMuted] = useState(false);

  useEffect(() => {
    const listener = addEventListener<[volume: number, muted: boolean]>(
      "cec_volume_update",
      (volume, muted) => {
        setVolume(volume);
        setMuted(muted);
      }
    );

    return () => {
      removeEventListener("cec_volume_update", listener);
    };
  }, []);

  return (
    <PanelSection title="CEC Volume">
      <PanelSectionRow>
        {volume === null
          ? "Waiting for volume change..."
          : muted
          ? "Muted"
          : `${volume}%`}
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem
          layout="below"
          onClick={() => getCurrentVolume()}
        >
          Refresh
        </ButtonItem>
      </PanelSectionRow>
    </PanelSection>
  );
}

export default definePlugin(() => {
  routerHook.addGlobalComponent("CECVolumeOSD", VolumeOverlay);

  const volumeListener = addEventListener<[volume: number, muted: boolean]>(
    "cec_volume_update",
    (volume, muted) => {
      volumeBus.dispatchEvent(
        new CustomEvent("update", { detail: { volume, muted } })
      );
    }
  );

  const pendingListener = addEventListener(
    "cec_volume_pending",
    () => {
      volumeBus.dispatchEvent(new CustomEvent("pending"));
    }
  );

  return {
    name: "CEC Volume OSD",
    titleView: <div className={staticClasses.Title}>CEC Volume OSD</div>,
    content: <Content />,
    icon: <FaVolumeUp />,
    onDismount() {
      removeEventListener("cec_volume_update", volumeListener);
      removeEventListener("cec_volume_pending", pendingListener);
      routerHook.removeGlobalComponent("CECVolumeOSD");
    },
  };
});
