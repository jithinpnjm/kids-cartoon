import { KeyRound, Wand2 } from "lucide-react";
import { useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { hasToken, initToken, setToken } from "@/api/client";
import { useStatus } from "@/api/hooks";
import { Shell } from "@/components/studio/shell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import Agents from "@/pages/Agents";
import Animation from "@/pages/Animation";
import Audio from "@/pages/Audio";
import Brief from "@/pages/Brief";
import Compose from "@/pages/Compose";
import FinalQA from "@/pages/FinalQA";
import Home from "@/pages/Home";
import Jobs from "@/pages/Jobs";
import NewEpisode from "@/pages/NewEpisode";
import Settings from "@/pages/Settings";
import Storyboard from "@/pages/Storyboard";
import Story from "@/pages/Story";
import World from "@/pages/World";

initToken();

function Gate({ children }: { children: React.ReactNode }) {
  const st = useStatus();
  const [t, setT] = useState("");
  if (hasToken() && !(st.error as any)?.status) return <>{children}</>;
  return (
    <div className="grid min-h-screen place-items-center p-6">
      <div className="glass w-full max-w-md rounded-4xl p-8 text-center">
        <div className="mx-auto mb-4 grid h-16 w-16 place-items-center rounded-3xl bg-brand shadow-2xl animate-float"><Wand2 className="h-8 w-8 text-white" /></div>
        <h1 className="font-display text-2xl font-black text-white">StoryForge Studio</h1>
        <p className="mt-2 text-sm text-zinc-400">Open the link printed by <code className="rounded bg-white/10 px-1.5">python -m storyforge serve</code>, or paste the session token from <code className="rounded bg-white/10 px-1.5">.storyforge/runtime.token</code>.</p>
        <form className="mt-6 flex gap-2" onSubmit={(e) => { e.preventDefault(); setToken(t); location.reload(); }}>
          <Input type="password" value={t} onChange={(e) => setT(e.target.value)} placeholder="Session token" />
          <Button variant="brand" type="submit"><KeyRound className="h-4 w-4" />Enter</Button>
        </form>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <Gate>
      <Shell>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/new" element={<NewEpisode />} />
          <Route path="/world" element={<World />} />
          <Route path="/ep/:slug/brief" element={<Brief />} />
          <Route path="/ep/:slug/story" element={<Story />} />
          <Route path="/ep/:slug/world" element={<World />} />
          <Route path="/ep/:slug/storyboard" element={<Storyboard />} />
          <Route path="/ep/:slug/animation" element={<Animation />} />
          <Route path="/ep/:slug/audio" element={<Audio />} />
          <Route path="/ep/:slug/compose" element={<Compose />} />
          <Route path="/ep/:slug/qa" element={<FinalQA />} />
          <Route path="/agents" element={<Agents />} />
          <Route path="/jobs" element={<Jobs />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </Shell>
    </Gate>
  );
}
