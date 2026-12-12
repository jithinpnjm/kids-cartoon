import * as S from "@radix-ui/react-select";
import { Check, ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export const inputCls =
  "w-full rounded-2xl bg-white/[0.04] px-4 py-2.5 text-sm text-zinc-100 ring-1 ring-white/10 placeholder:text-zinc-500 focus:outline-none focus:ring-2 focus:ring-violet-400/60 transition";

export function Field({ label, hint, children, className }: { label: string; hint?: string; children: React.ReactNode; className?: string }) {
  return (
    <label className={cn("block", className)}>
      <span className="mb-1.5 block text-xs font-semibold text-zinc-300">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[11px] text-zinc-500">{hint}</span>}
    </label>
  );
}

export function Input(p: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...p} className={cn(inputCls, p.className)} />;
}
export function Textarea(p: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...p} className={cn(inputCls, "min-h-[96px] resize-y leading-relaxed", p.className)} />;
}

export function Select({ value, onChange, options, placeholder, className }: {
  value?: string; onChange: (v: string) => void; options: { value: string; label: React.ReactNode; disabled?: boolean }[];
  placeholder?: string; className?: string;
}) {
  return (
    <S.Root value={value} onValueChange={onChange}>
      <S.Trigger className={cn(inputCls, "flex items-center justify-between gap-2 text-left", className)}>
        <S.Value placeholder={placeholder} />
        <S.Icon><ChevronDown className="h-4 w-4 text-zinc-400" /></S.Icon>
      </S.Trigger>
      <S.Portal>
        <S.Content position="popper" sideOffset={6} className="z-[70] max-h-80 min-w-[var(--radix-select-trigger-width)] overflow-hidden rounded-2xl bg-ink-800 p-1 shadow-2xl ring-1 ring-white/10">
          <S.Viewport>
            {options.map((o) => (
              <S.Item key={o.value} value={o.value} disabled={o.disabled}
                className="relative flex cursor-pointer select-none items-center gap-2 rounded-xl px-3 py-2 pr-8 text-sm text-zinc-200 outline-none data-[disabled]:opacity-40 data-[highlighted]:bg-violet-500/20">
                <S.ItemText>{o.label}</S.ItemText>
                <S.ItemIndicator className="absolute right-2"><Check className="h-4 w-4 text-violet-300" /></S.ItemIndicator>
              </S.Item>
            ))}
          </S.Viewport>
        </S.Content>
      </S.Portal>
    </S.Root>
  );
}
