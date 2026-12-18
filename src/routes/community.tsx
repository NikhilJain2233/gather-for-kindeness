/** Page: Community hub ( /community ) — channels and chat. */
import { createFileRoute } from "@tanstack/react-router";
import { BookOpen, ClipboardList, Megaphone, Send } from "lucide-react";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { z } from "zod";

import { AppShell } from "@/components/blanket/AppShell";
import { Avatar, Chip, PageHeader, Panel } from "@/components/blanket/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { FIRST_POST_XP } from "@/game/logic";
import { CHANNELS, OTHER_PLAYERS } from "@/game/seed";
import { useGame } from "@/game/store";
import { pageHead } from "@/lib/page-head";
import { cn } from "@/lib/utils";

// The open channel lives in the page address so it can be linked and shared.
const searchSchema = z.object({ channel: z.string().optional() });

export const Route = createFileRoute("/community")({
  validateSearch: searchSchema,
  head: () =>
    pageHead(
      "Community hub",
      "Chat with donors and volunteers, plan convoys and follow the Winter Warmth Drive.",
    ),
  component: CommunityPage,
});

function CommunityPage() {
  const { state, actions } = useGame();
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const [draft, setDraft] = useState("");

  const channel = CHANNELS.find((c) => c.id === search.channel) ?? CHANNELS[4] ?? CHANNELS[0];
  if (!channel) return null;
  const messages = state.messages.filter((m) => m.channel === channel.id);
  const slug = channel.label.toLowerCase().replace(/ /g, "-");

  const send = (event: FormEvent) => {
    event.preventDefault();
    const wasFirstPost = state.posts === 0;
    const result = actions.post(channel.id, draft);
    if (!result.ok) return;
    setDraft("");
    if (wasFirstPost) toast.success(`+${FIRST_POST_XP} XP for helping the community.`);
  };

  return (
    <AppShell>
      <PageHeader
        eyebrow="Community"
        title="Community hub"
        description="Donors and volunteers talk, convoy and cheer each other on."
      />

      <div className="grid gap-6 lg:grid-cols-[220px_minmax(0,1fr)] xl:grid-cols-[220px_minmax(0,1fr)_260px]">
        {/* Channels */}
        <Panel className="self-start p-3 sm:p-3">
          <p className="px-2 pt-1 pb-2 text-xs font-semibold tracking-wider text-muted-foreground uppercase">
            Channels
          </p>
          <nav aria-label="Channels" className="flex gap-1 overflow-x-auto lg:flex-col">
            {CHANNELS.map((item) => (
              <button
                key={item.id}
                type="button"
                aria-current={item.id === channel.id ? "page" : undefined}
                onClick={() =>
                  void navigate({ to: ".", search: { channel: item.id }, replace: true })
                }
                className={cn(
                  "flex shrink-0 cursor-pointer items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-sm whitespace-nowrap transition-colors hover:bg-accent",
                  item.id === channel.id && "bg-secondary font-semibold text-secondary-foreground",
                )}
              >
                <span># {item.label}</span>
                {item.live ? <Chip tone="coral">Live</Chip> : null}
              </button>
            ))}
          </nav>
        </Panel>

        {/* Conversation */}
        <Panel className="flex min-h-[28rem] flex-col">
          <div className="border-b pb-4">
            <h2 className="text-xl font-semibold"># {slug}</h2>
            <p className="text-sm text-muted-foreground">
              Winter Warmth Drive • goal: 500 blankets across 6 shelters
            </p>
          </div>

          <ul className="flex-1 space-y-4 py-5" aria-label="Messages">
            {messages.length === 0 ? (
              <li className="text-muted-foreground">
                No messages yet. Say hello to start the conversation.
              </li>
            ) : (
              messages.map((message) => (
                <li key={message.id} className="flex gap-3">
                  <Avatar name={message.author} />
                  <div className="min-w-0">
                    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                      <b>{message.author}</b>
                      <Chip>{message.role}</Chip>
                      <span className="text-xs text-muted-foreground">{message.time}</span>
                    </p>
                    <p className="mt-1.5 inline-block rounded-xl rounded-tl-sm bg-muted px-3.5 py-2 break-words">
                      {message.text}
                    </p>
                  </div>
                </li>
              ))
            )}
          </ul>

          <form onSubmit={send} className="flex gap-2 border-t pt-4">
            <Input
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="Message this channel…"
              aria-label="Message"
              className="h-11 rounded-lg bg-background"
            />
            <Button type="submit" className="h-11 rounded-lg font-semibold">
              <Send /> Send
            </Button>
          </form>
        </Panel>

        {/* Side info */}
        <div className="space-y-4 lg:col-span-2 xl:col-span-1">
          <Panel>
            <p className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
              Online members
            </p>
            <ul className="mt-3 space-y-3">
              {OTHER_PLAYERS.slice(0, 3).map((player) => (
                <li key={player.name} className="flex items-center gap-3 text-sm">
                  <span className="relative">
                    <Avatar name={player.name} size="sm" />
                    <span className="absolute -right-0.5 -bottom-0.5 size-2.5 rounded-full bg-primary ring-2 ring-card" />
                  </span>
                  <span>
                    <span className="font-semibold">{player.name}</span>
                    <span className="block text-xs text-muted-foreground">Lv.{player.level}</span>
                  </span>
                </li>
              ))}
            </ul>
          </Panel>

          <section className="rounded-xl bg-ember-soft p-5 text-ember-soft-foreground">
            <p className="flex items-center gap-2 font-semibold">
              <Megaphone className="size-4" /> Team announcement
            </p>
            <p className="mt-2 text-sm text-foreground">
              Double XP weekend starts Friday 6 PM. All City Rescue deliveries earn +50 bonus XP.
            </p>
          </section>

          <Panel>
            <p className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
              Shared resources
            </p>
            <p className="mt-3 flex items-center gap-2 text-sm">
              <BookOpen className="size-4 text-primary" /> Shelter drop-off guide
            </p>
            <p className="mt-2 flex items-center gap-2 text-sm">
              <ClipboardList className="size-4 text-primary" /> Winter safety checklist
            </p>
          </Panel>
        </div>
      </div>
    </AppShell>
  );
}
