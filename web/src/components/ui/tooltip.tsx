import * as T from "@radix-ui/react-tooltip";

export function Tip({ label, children, side = "top" }: { label: React.ReactNode; children: React.ReactNode; side?: "top" | "right" | "bottom" | "left" }) {
  return (
    <T.Root>
      <T.Trigger asChild>{children}</T.Trigger>
      <T.Portal>
        <T.Content side={side} sideOffset={8} className="z-[60] max-w-xs rounded-xl bg-ink-800 px-3 py-1.5 text-xs text-zinc-200 shadow-xl ring-1 ring-white/10">
          {label}
        </T.Content>
      </T.Portal>
    </T.Root>
  );
}
