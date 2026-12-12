import { AlertTriangle, ImageOff, Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ArtifactOut } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Tip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

export function StaleBadge({ a }: { a?: ArtifactOut | null }) {
  if (!a?.stale) return null;
  return (
    <Tip label={a.stale_reason ?? "an upstream input changed"}>
      <span><Badge tone="amber"><AlertTriangle className="h-3 w-3" />stale</Badge></span>
    </Tip>
  );
}

export function VersionBadge({ a }: { a?: ArtifactOut | null }) {
  if (!a?.current) return null;
  return <Badge tone="neutral">v{a.current.version}</Badge>;
}

/** Image thumbnail that plays the clip on hover when one exists. */
export function Thumb({ image, video, alt, className, aspect = "aspect-video", children }: {
  image?: string | null; video?: string | null; alt: string; className?: string; aspect?: string; children?: React.ReactNode;
}) {
  const v = useRef<HTMLVideoElement>(null);
  const [hover, setHover] = useState(false);
  useEffect(() => {
    if (!v.current) return;
    if (hover) v.current.play().catch(() => {});
    else { v.current.pause(); v.current.currentTime = 0; }
  }, [hover]);
  return (
    <div className={cn("checker group relative overflow-hidden rounded-2xl", aspect, className)}
      onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}>
      {image ? (
        <img src={image} alt={alt} loading="lazy" className="h-full w-full object-cover transition duration-500 group-hover:scale-[1.03]" />
      ) : (
        <div className="grid h-full w-full place-items-center text-zinc-600"><ImageOff className="h-7 w-7" /></div>
      )}
      {video && (
        <>
          <video ref={v} src={video} muted loop playsInline preload="none"
            className={cn("absolute inset-0 h-full w-full object-cover transition-opacity", hover ? "opacity-100" : "opacity-0")} />
          <span className={cn("absolute bottom-2 right-2 grid h-7 w-7 place-items-center rounded-full bg-black/55 text-white backdrop-blur transition", hover && "opacity-0")}>
            <Play className="h-3.5 w-3.5 fill-current" />
          </span>
        </>
      )}
      {children}
    </div>
  );
}

/** Small audio player with a real waveform decoded in the browser. */
export function Waveform({ src, color = "#a78bfa", height = 44 }: { src?: string | null; color?: string; height?: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const audio = useRef<HTMLAudioElement>(null);
  const [peaks, setPeaks] = useState<number[] | null>(null);
  const [playing, setPlaying] = useState(false);
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    if (!src) return;
    let dead = false;
    fetch(src).then((r) => r.arrayBuffer()).then((buf) => new AudioContext().decodeAudioData(buf)).then((ab) => {
      const d = ab.getChannelData(0), n = 90, step = Math.floor(d.length / n) || 1, out: number[] = [];
      for (let i = 0; i < n; i++) {
        let m = 0;
        for (let j = i * step; j < Math.min(d.length, (i + 1) * step); j++) m = Math.max(m, Math.abs(d[j]));
        out.push(m);
      }
      const mx = Math.max(...out, 0.01);
      if (!dead) setPeaks(out.map((x) => x / mx));
    }).catch(() => !dead && setPeaks(Array.from({ length: 90 }, (_, i) => 0.25 + 0.2 * Math.abs(Math.sin(i / 3)))));
    return () => { dead = true; };
  }, [src]);

  useEffect(() => {
    const c = canvas.current;
    if (!c || !peaks) return;
    const dpr = window.devicePixelRatio || 1, w = c.clientWidth, h = height;
    c.width = w * dpr; c.height = h * dpr;
    const g = c.getContext("2d")!;
    g.scale(dpr, dpr);
    const bw = w / peaks.length;
    peaks.forEach((p, i) => {
      const bh = Math.max(2, p * (h - 6));
      g.fillStyle = i / peaks.length <= progress ? color : "rgba(255,255,255,0.18)";
      g.beginPath();
      g.roundRect(i * bw + 1, (h - bh) / 2, Math.max(1.5, bw - 2), bh, 2);
      g.fill();
    });
  }, [peaks, progress, color, height]);

  if (!src) return <div className="flex items-center rounded-2xl bg-white/[0.03] px-3 text-xs text-zinc-500 ring-1 ring-white/5" style={{ height }}>not recorded yet</div>;
  return (
    <div className="flex items-center gap-3">
      <button onClick={() => (playing ? audio.current?.pause() : audio.current?.play())}
        className="grid h-9 w-9 shrink-0 place-items-center rounded-full text-ink-950 shadow-lg transition hover:scale-105" style={{ background: color }}>
        {playing ? <Pause className="h-4 w-4 fill-current" /> : <Play className="ml-0.5 h-4 w-4 fill-current" />}
      </button>
      <canvas ref={canvas} className="w-full cursor-pointer" style={{ height }}
        onClick={(e) => {
          const a = audio.current; if (!a?.duration) return;
          const r = (e.target as HTMLCanvasElement).getBoundingClientRect();
          a.currentTime = ((e.clientX - r.left) / r.width) * a.duration; a.play();
        }} />
      <audio ref={audio} src={src} preload="none" onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
        onEnded={() => { setPlaying(false); setProgress(0); }}
        onTimeUpdate={(e) => setProgress(e.currentTarget.currentTime / (e.currentTarget.duration || 1))} />
    </div>
  );
}

export function Empty({ icon, title, children }: { icon: React.ReactNode; title: string; children?: React.ReactNode }) {
  return (
    <div className="glass flex flex-col items-center justify-center gap-3 rounded-4xl px-8 py-14 text-center">
      <div className="grid h-14 w-14 place-items-center rounded-3xl bg-brand text-white shadow-xl animate-float">{icon}</div>
      <div className="font-display text-xl font-extrabold text-white">{title}</div>
      <div className="max-w-md text-sm text-zinc-400">{children}</div>
    </div>
  );
}
