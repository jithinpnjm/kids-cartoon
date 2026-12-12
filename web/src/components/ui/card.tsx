import { motion, type HTMLMotionProps } from "framer-motion";
import { cn } from "@/lib/utils";

export function Card({ className, glow, ...p }: HTMLMotionProps<"div"> & { glow?: string }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ type: "spring", stiffness: 260, damping: 26 }}
      className={cn("glass relative rounded-3xl", className)}
      style={glow ? { boxShadow: `0 20px 60px -30px ${glow}` } : undefined}
      {...p}
    />
  );
}

export function SectionTitle({ eyebrow, title, children, className }: { eyebrow?: string; title: string; children?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-wrap items-end justify-between gap-4", className)}>
      <div>
        {eyebrow && <div className="mb-1 text-[11px] font-bold uppercase tracking-[0.18em] text-violet-300/80">{eyebrow}</div>}
        <h1 className="font-display text-3xl font-extrabold tracking-tight text-white">{title}</h1>
      </div>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}
