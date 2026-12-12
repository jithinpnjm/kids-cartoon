import * as D from "@radix-ui/react-dialog";
import { AnimatePresence, motion } from "framer-motion";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

export function Drawer({ open, onOpenChange, title, subtitle, children, width = "max-w-2xl", side = "right" }: {
  open: boolean; onOpenChange: (o: boolean) => void; title: React.ReactNode; subtitle?: React.ReactNode;
  children: React.ReactNode; width?: string; side?: "right" | "center";
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <AnimatePresence>
        {open && (
          <D.Portal forceMount>
            <D.Overlay asChild forceMount>
              <motion.div className="fixed inset-0 z-40 bg-black/55 backdrop-blur-sm" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
            </D.Overlay>
            <D.Content asChild forceMount>
              <motion.div
                className={cn("glass-strong fixed z-50 flex flex-col overflow-hidden shadow-2xl focus:outline-none",
                  side === "right" ? "inset-y-3 right-3 w-[calc(100%-1.5rem)] rounded-4xl" : "left-1/2 top-1/2 max-h-[88vh] w-[calc(100%-2rem)] -translate-x-1/2 -translate-y-1/2 rounded-4xl",
                  width)}
                initial={side === "right" ? { x: 60, opacity: 0 } : { scale: 0.96, opacity: 0 }}
                animate={side === "right" ? { x: 0, opacity: 1 } : { scale: 1, opacity: 1 }}
                exit={side === "right" ? { x: 60, opacity: 0 } : { scale: 0.96, opacity: 0 }}
                transition={{ type: "spring", stiffness: 320, damping: 32 }}
              >
                <div className="flex items-start justify-between gap-4 border-b border-white/8 px-6 py-5">
                  <div>
                    <D.Title className="font-display text-xl font-extrabold text-white">{title}</D.Title>
                    {subtitle && <D.Description className="mt-0.5 text-sm text-zinc-400">{subtitle}</D.Description>}
                  </div>
                  <D.Close className="rounded-full p-2 text-zinc-400 hover:bg-white/10 hover:text-white"><X className="h-5 w-5" /></D.Close>
                </div>
                <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>
              </motion.div>
            </D.Content>
          </D.Portal>
        )}
      </AnimatePresence>
    </D.Root>
  );
}
