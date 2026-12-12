import { cva, type VariantProps } from "class-variance-authority";
import { motion, type HTMLMotionProps } from "framer-motion";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

const button = cva(
  "relative inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-full font-semibold transition-colors disabled:pointer-events-none disabled:opacity-45 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-400/70",
  {
    variants: {
      variant: {
        brand: "bg-brand text-white shadow-[0_8px_30px_-8px_rgb(236_72_153/0.55)] hover:brightness-110",
        glass: "glass text-zinc-100 hover:bg-white/10",
        ghost: "text-zinc-300 hover:bg-white/8 hover:text-white",
        success: "bg-emerald-500/90 text-white hover:bg-emerald-400 shadow-[0_8px_24px_-10px_rgb(16_185_129/0.7)]",
        danger: "bg-rose-500/15 text-rose-200 ring-1 ring-rose-400/30 hover:bg-rose-500/25",
        soft: "bg-violet-500/15 text-violet-100 ring-1 ring-violet-400/25 hover:bg-violet-500/25",
      },
      size: { sm: "h-8 px-3 text-xs", md: "h-10 px-4 text-sm", lg: "h-12 px-6 text-base", icon: "h-9 w-9" },
    },
    defaultVariants: { variant: "glass", size: "md" },
  },
);

type Props = HTMLMotionProps<"button"> & VariantProps<typeof button> & { loading?: boolean };

export function Button({ className, variant, size, loading, children, disabled, ...p }: Props) {
  return (
    <motion.button
      whileHover={{ y: -1 }}
      whileTap={{ scale: 0.97 }}
      className={cn(button({ variant, size }), className)}
      disabled={disabled || loading}
      {...p}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}
      {children as React.ReactNode}
    </motion.button>
  );
}
