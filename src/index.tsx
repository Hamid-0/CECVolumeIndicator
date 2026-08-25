/**
 * Frontend for CEC Volume OSD.
 *
 * Shows a floating volume bar when volume changes are detected via HDMI-CEC.
 * Uses routerHook.addGlobalComponent() to render inside Steam's React tree.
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

function VolumeOverlay() {
  const [volume, setVolume] = useState<number | null>(null);
  const [muted, setMuted] = useState(false);
  const [visible, setVisible] = useState(false);
  const hideTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const handler = (e: Event) => {
      const { volume, muted } = (e as CustomEvent<VolumeDetail>).detail;
      setVolume(volume);
      setMuted(muted);
      setVisible(true);

      if (hideTimer.current) clearTimeout(hideTimer.current);
      hideTimer.current = setTimeout(() => setVisible(false), 1200);
    };
    volumeBus.addEventListener("update", handler);
    return () => {
      volumeBus.removeEventListener("update", handler);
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
        color: "#fff",
        fontSize: "14px",
        fontWeight: 500,
        letterSpacing: "0.3px",
        textAlign: "center",
      }}>
        {muted ? "Muted" : `Volume  ${volume}%`}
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
          background: "#fff",
          transition: "width 0.1s ease-out",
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

  return {
    name: "CEC Volume OSD",
    titleView: <div className={staticClasses.Title}>CEC Volume OSD</div>,
    content: <Content />,
    icon: <FaVolumeUp />,
    onDismount() {
      removeEventListener("cec_volume_update", volumeListener);
      routerHook.removeGlobalComponent("CECVolumeOSD");
    },
  };
});
