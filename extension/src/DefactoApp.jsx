// The defacto app: stories several outlets cover, one story as a neutral brief that says
// who reported each sentence, and a chart of outlets with the reader's own dot.
// Served by the local server at /app, so API calls are same-origin.
import { AspectRatio } from "@astryxdesign/core/AspectRatio";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { ClickableCard } from "@astryxdesign/core/ClickableCard";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { Layout, LayoutContent, LayoutHeader } from "@astryxdesign/core/Layout";
import { Link } from "@astryxdesign/core/Link";
import { List, ListItem } from "@astryxdesign/core/List";
import { Section } from "@astryxdesign/core/Section";
import { Selector } from "@astryxdesign/core/Selector";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Slider } from "@astryxdesign/core/Slider";
import { Switch } from "@astryxdesign/core/Switch";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Token } from "@astryxdesign/core/Token";
import { Tooltip } from "@astryxdesign/core/Tooltip";
import { VStack } from "@astryxdesign/core/VStack";
import { useCallback, useEffect, useRef, useState } from "react";
import { LeanChart, METRICS, PRESETS } from "./LeanChart.jsx";
import { LeanChart3D } from "./LeanChart3D.jsx";
import { RATED_MIN, SERVED_MIN, blindSpot, layers, leanWords, nextStory, paragraphs, photos, plottable, ratingPattern, segments, shares, sourceMix, steer, storyKey, tint } from "./brief.js";

const API = location.protocol.startsWith("http") ? "" : "http://localhost:8000";
const LEAN_TOKEN = { left: "blue", centre: "gray", right: "red" };

async function api(path, body, method) {
  const res = await fetch(API + path, body === undefined ? { method: method || "GET" } : {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

// An outlet's name in its rating colour: opens the article at the outlet, or here when `onOpen` is given.
const OutletToken = ({ a, onOpen }) => <Token size="sm" color={LEAN_TOKEN[a.lean] || "default"} label={a.outlet} {...(onOpen ? { onClick: () => onOpen(a) } : { href: a.url })} />;

const VIEWS = ["stories", "read", "chart", "history", "feeds"];
const loadSeen = () => { try { return new Set(JSON.parse(localStorage.getItem("defacto.seen") || "[]")); } catch { return new Set(); } };

export function DefactoApp() {
  // The address says which view is open: /app#chart, /app#read=<article link> (how the extension opens
  // an article here as a rewrite), or /app#article=<link> (that one outlet's article, read here).
  const hash = decodeURIComponent(location.hash.slice(1));
  const linked = hash.startsWith("read=") ? { url: hash.slice(5) } : hash.startsWith("article=") ? { article: hash.slice(8) } : null;
  const [view, setViewState] = useState(linked ? "read" : VIEWS.includes(hash) ? hash : "stories");
  const [link, setLink] = useState("");
  // { title, request, back } for the Read view. request: { urls } or { url } for a rewrite, { article } for one outlet's article.
  const [reading, setReading] = useState(linked ? { title: linked.url || linked.article, request: linked } : null);
  const [feed, setFeed] = useState(null);
  const [feedError, setFeedError] = useState(null);
  const [seen, setSeen] = useState(loadSeen); // stories opened on this computer

  const loadFeed = useCallback(() => api("/feed").then(setFeed).catch(() => setFeedError("The defacto server isn't running.")), []);
  useEffect(() => { loadFeed(); }, [loadFeed]);
  // While the server pulls feeds or writes rewrites, look again so cards fill in by themselves.
  useEffect(() => {
    if (!feed?.working) return;
    const t = setTimeout(loadFeed, 15000);
    return () => clearTimeout(t);
  }, [feed, loadFeed]);

  // The address keeps what is open, so a reload or a shared link comes back to the same story or article.
  const address = (v, r) => {
    const q = v === "read" && r ? r.request : {};
    return q.article ? `article=${encodeURIComponent(q.article)}` : q.url || q.urls ? `read=${encodeURIComponent(q.url || q.urls[0])}` : v;
  };
  const setView = (v, r = reading) => {
    history.replaceState(null, "", `#${address(v, r)}`);
    setViewState(v);
  };
  const read = (title, request) => {
    if (request.urls) {
      const next = new Set(seen).add(storyKey(request.urls));
      setSeen(next);
      try { localStorage.setItem("defacto.seen", JSON.stringify([...next].slice(-500))); } catch { /* private mode */ }
    }
    // An outlet's article opened from a story remembers the story, so the reader can go back to it.
    const next = { title, request, back: request.article && reading && !reading.request.article ? reading : null };
    setReading(next);
    setView("read", next);
    window.scrollTo(0, 0);
    document.querySelector("main")?.scrollTo?.(0, 0);
  };
  const openStory = (s) => read(s.title, { urls: s.urls });
  const openLink = () => link.trim().startsWith("http") && read(link.trim(), { url: link.trim() });
  const upNext = feed && reading?.request.urls ? nextStory(feed.stories, storyKey(reading.request.urls), seen) : feed?.stories.find((s) => !seen.has(storyKey(s.urls))) || null;

  return (
    <Layout
      height="fill"
      contentWidth={1040}
      header={
        <LayoutHeader hasDivider>
          <HStack gap={4} vAlign="center" hAlign="between" paddingInline={4} paddingBlock={3} wrap="wrap">
            <Heading level={1} type="display-3">defacto</Heading>
            <SegmentedControl label="View" value={view} onChange={setView}>
              <SegmentedControlItem value="stories" label="Today" />
              <SegmentedControlItem value="read" label="Read" />
              <SegmentedControlItem value="chart" label="Chart" />
              <SegmentedControlItem value="history" label="Your reading" />
              <SegmentedControlItem value="feeds" label="Your feeds" />
            </SegmentedControl>
            <HStack gap={2} vAlign="end">
              <TextInput label="Article link" isLabelHidden type="url" width="min(300px, 58vw)" value={link} onChange={setLink} onEnter={openLink} placeholder="Paste an article link" hasClear />
              <Button variant="primary" label="Rewrite" isDisabled={!link.trim().startsWith("http")} onClick={openLink} />
            </HStack>
          </HStack>
        </LayoutHeader>
      }
      content={
        <LayoutContent isScrollable={false}>{/* the page scrolls, so the article meter can stick to its top */}
          {view === "stories" && <Stories feed={feed} setFeed={setFeed} error={feedError} seen={seen} onOpen={openStory} onRead={read} />}
          {view === "read" && <Read reading={reading} onRead={read} upNext={upNext} onOpen={openStory} onBack={() => setView("stories")} />}
          {view === "chart" && <Chart />}
          {view === "history" && <History />}
          {view === "feeds" && <Feeds />}
        </LayoutContent>
      }
    />
  );
}

function Loading({ label }) {
  return (
    <Section>
      <VStack gap={4}>
        <Text type="supporting" color="secondary">{label}</Text>
        {[0, 1, 2, 3].map((i) => <Skeleton key={i} index={i} height={i === 0 ? 40 : 20} />)}
      </VStack>
    </Section>
  );
}

const ago = (at) => {
  const min = Math.round((Date.now() / 1000 - at) / 60);
  return min < 60 ? `${min} min ago` : min < 1440 ? `${Math.round(min / 60)} h ago` : `${Math.round(min / 1440)} d ago`;
};

// `by`: the outlet whose photo it is, shown as a credit under it.
const Photo = ({ src, ratio, by }) => (
  <VStack gap={1}>
    <AspectRatio ratio={ratio} fit="cover">
      <img src={src} alt="" loading="lazy" referrerPolicy="no-referrer" />
    </AspectRatio>
    {by && <Text type="supporting" color="secondary">{`Photo: ${by}`}</Text>}
  </VStack>
);

// How many left-, centre- and right-rated outlets: one thin bar.
function SplitBar({ split }) {
  const p = shares(split);
  return (
    <svg width="100%" height="6" viewBox="0 0 100 6" preserveAspectRatio="none" role="img" aria-label={`${split.left} left-rated, ${split.centre} centre-rated, ${split.right} right-rated outlets`}>
      <rect x="0" width={p.left} height="6" fill={DOT_COLOR.left} />
      <rect x={p.left} width={p.centre} height="6" fill={DOT_COLOR.centre} />
      <rect x={p.left + p.centre} width={100 - p.left - p.centre} height="6" fill={p.n ? DOT_COLOR.right : "var(--color-border)"} />
    </svg>
  );
}
const splitWords = (split) => ["left", "centre", "right"].filter((k) => split[k]).map((k) => `${split[k]} ${k}`).join(" · ");
const minutes = (words) => `${Math.max(1, Math.round(words / 220))} min read`;

function StoryCard({ story, isLead, isSeen, isWorking, onOpen }) {
  const n = story.split.left + story.split.centre + story.split.right;
  return (
    <ClickableCard label={story.title} padding={0} onClick={() => onOpen(story)}>
      <VStack gap={0}>
        {story.image && <Photo src={story.image} ratio={16 / 9} />}
        <VStack gap={3} padding={5}>
          {story.image && story.image_by && <Text type="supporting" color="secondary">{`Photo: ${story.image_by}`}</Text>}
          <HStack gap={2} vAlign="center" hAlign="between">
            <Text type="label" color="secondary">{`${story.topic} · ${ago(story.at)}`}</Text>
            <HStack gap={1}>
              {blindSpot(story.split) && <Token size="sm" color={LEAN_TOKEN[blindSpot(story.split)]} label={`No ${blindSpot(story.split)}-rated outlet covers this`} />}
              {isSeen && <Token size="sm" label="Read" />}
            </HStack>
          </HStack>
          <Heading level={3} type={isLead ? "display-3" : undefined}>{story.title}</Heading>
          {story.dek && <Text color="secondary" maxLines={3}>{story.dek}</Text>}
          {story.hook && (
            <Card padding={3} variant="muted">
              <VStack gap={1}>
                <Text type="label" weight="semibold">{`Only ${story.hook.by} reported`}</Text>
                <Text maxLines={3}>{story.hook.text}</Text>
              </VStack>
            </Card>
          )}
          <VStack gap={1}>
            <SplitBar split={story.split} />
            <Text type="supporting" color="secondary">
              {[`${n} outlets`, splitWords(story.split), story.ready ? minutes(story.words) : isWorking ? "rewrite being written…" : null].filter(Boolean).join(" · ")}
            </Text>
          </VStack>
        </VStack>
      </VStack>
    </ClickableCard>
  );
}

// Said once, before the reader finds the switch: what the extension sends where. Gone when they answer.
function Notice() {
  const [isOn, setOn] = useState(null); // null until the setting is known, or once the notice is answered
  useEffect(() => {
    if (localStorage.getItem("defacto.told")) return;
    api("/settings").then((s) => setOn(!!s.background)).catch(() => {});
  }, []);
  if (!isOn) return null;
  const answer = (keep) => {
    try { localStorage.setItem("defacto.told", "1"); } catch { /* private mode */ }
    setOn(null);
    if (!keep) api("/settings", { background: false }).catch(() => {});
  };
  return (
    <Banner
      status="info"
      title="With the browser extension, defacto reads along"
      description="Each news article you open at a known outlet is sent to Claude for a lean estimate, and its title joins a list in a file on this computer. That list is your dot on the chart. You can change this later under Chart."
      endContent={<HStack gap={2}><Button size="sm" label="Switch it off" onClick={() => answer(false)} /><Button size="sm" variant="primary" label="Keep it on" onClick={() => answer(true)} /></HStack>}
    />
  );
}

const SIDES = ["left", "centre", "right"];
const loadGuesses = () => { try { return JSON.parse(localStorage.getItem("defacto.guess")) || { asked: [], right: 0 }; } catch { return { asked: [], right: 0 }; } };

// The opening of an article with its outlet hidden: the reader says which side wrote it, then sees who did.
function Guess({ onRead }) {
  const [q, setQ] = useState(null); // the passage; { message } when there is none
  const [said, setSaid] = useState(null);
  const [tally, setTally] = useState(loadGuesses); // addresses asked and how many the reader got right, kept on this computer
  const [isHidden, setHidden] = useState(false);
  const ask = useCallback((asked) => {
    setSaid(null);
    setQ(null);
    api(`/guess?skip=${encodeURIComponent(asked.slice(-40).join(" "))}`).then(setQ).catch(() => setQ({ message: "offline" }));
  }, []);
  useEffect(() => { ask(loadGuesses().asked); }, [ask]);

  if (isHidden || q?.message) return null;
  const answer = (side) => {
    const next = { asked: [...tally.asked, q.url], right: tally.right + (side === q.rating ? 1 : 0) };
    setSaid(side);
    setTally(next);
    try { localStorage.setItem("defacto.guess", JSON.stringify(next)); } catch { /* private mode */ }
  };
  return (
    <Card padding={5}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" gap={2}>
          <Heading level={3}>Which side wrote this?</Heading>
          <Button size="sm" variant="ghost" label="Hide" onClick={() => setHidden(true)} />
        </HStack>
        {!q ? <Skeleton height={120} /> : (
          <>
            <Text type="supporting" color="secondary">The opening of a news article from one of the outlets defacto follows. Its name is hidden.</Text>
            {q.text.split("\n\n").map((p, i) => <Text key={i} as="p">{p}</Text>)}
            {!said ? (
              <HStack gap={2} wrap="wrap">
                {SIDES.map((side) => <Button key={side} label={side === "centre" ? "Centre" : `The ${side}`} onClick={() => answer(side)} />)}
              </HStack>
            ) : (
              <VStack gap={2}>
                <Banner
                  status={said === q.rating ? "success" : "info"}
                  title={`${said === q.rating ? "Yes." : `You said ${said === "centre" ? "the centre" : `the ${said}`}.`} It is from ${q.outlet}, which AllSides rates ${q.rating || "nowhere"}.`}
                  description={`Reading only the text, defacto put this article ${q.tilt > 0 ? "right" : "left"} of centre (${q.tilt > 0 ? "+" : ""}${q.tilt} on a scale of -2 to +2)${q.loaded != null ? `, with ${Math.round(q.loaded * 100)}% of its sentences in loaded wording` : ""}. You have ${tally.right} of ${tally.asked.length} right.`}
                />
                <HStack gap={2} wrap="wrap">
                  <Button variant="primary" label="Another" onClick={() => ask(tally.asked)} />
                  <Button label="Read the article" onClick={() => onRead(q.title, { article: q.url })} />
                </HStack>
              </VStack>
            )}
          </>
        )}
      </VStack>
    </Card>
  );
}

function Stories({ feed, setFeed, error, seen, onOpen, onRead }) {
  const [busy, setBusy] = useState(false);
  const [topic, setTopic] = useState("All");
  const [count, setCount] = useState(6);
  const more = useRef(null);

  // The feed keeps coming as the reader nears its end.
  useEffect(() => {
    if (!more.current) return;
    const watch = new IntersectionObserver((e) => e[0].isIntersecting && setCount((c) => c + 6), { rootMargin: "600px" });
    watch.observe(more.current);
    return () => watch.disconnect();
  }, [feed, topic]);

  const refresh = () => {
    setBusy(true);
    api("/feed/refresh", {}).then(setFeed).catch(() => {}).finally(() => setBusy(false));
  };

  if (error) return <EmptyState title={error} description="Start it, then reload this page." />;
  if (!feed) return <Loading label="Loading today's stories…" />;
  const BLIND = "Blind spots"; // stories one side's outlets cover and the other side's do not
  const topics = ["All", ...(feed.stories.some((s) => blindSpot(s.split)) ? [BLIND] : []), ...[...new Set(feed.stories.map((s) => s.topic))].sort((a, b) => (a === "Other") - (b === "Other"))];
  const list = feed.stories.filter((s) => topic === "All" || (topic === BLIND ? blindSpot(s.split) : s.topic === topic));
  const old = feed.at && Date.now() / 1000 - feed.at > 20 * 3600;
  const done = feed.stories.filter((s) => seen.has(storyKey(s.urls))).length;
  return (
    <Section>
      <HStack hAlign="center">
        <VStack gap={5} maxWidth={680} style={{ flex: "1 1 min(480px, 100%)", minWidth: 0 }}>
          <HStack hAlign="between" vAlign="center" gap={4} wrap="wrap">
            <VStack gap={0}>
              <Heading level={2}>{old ? "The latest, from every side" : "Today, from every side"}</Heading>
              <Text type="supporting" color="secondary">What outlets on the left, centre and right report, rewritten as one story. Nothing here is fact-checked: you see what the outlets agree on, and who alone said what.</Text>
              <Text type="supporting" color="secondary">
                {feed.at ? `${feed.stories.length} stories two or more outlets are covering · updated ${ago(feed.at)}${done ? ` · you read ${done}` : ""}` : "No feed pulled yet."}
              </Text>
            </VStack>
            <Button size="sm" label={feed.at ? "Refresh" : "Pull the feeds"} isLoading={busy} onClick={refresh} />
          </HStack>
          {topics.length > 2 && (
            <HStack style={{ overflowX: "auto", scrollbarWidth: "none" }}>
              <VStack style={{ flex: "none" }}>
                <SegmentedControl label="Topic" size="sm" value={topic} onChange={(t) => { setTopic(t); setCount(6); }}>
                  {topics.map((t) => <SegmentedControlItem key={t} value={t} label={t} />)}
                </SegmentedControl>
              </VStack>
            </HStack>
          )}
          {feed.message && <Banner status="warning" title={feed.message} description={old ? `These stories were pulled ${ago(feed.at)}.` : undefined} />}
          <Notice />
          {topic === "All" && <Guess onRead={onRead} />}
          {topic === BLIND && <Text type="supporting" color="secondary">Stories that two or more outlets on one side are covering and no outlet on the other side is, among the outlets defacto follows.</Text>}
          {list.slice(0, count).map((s, i) => (
            <StoryCard key={storyKey(s.urls)} story={s} isLead={i === 0} isSeen={seen.has(storyKey(s.urls))} isWorking={feed.working} onOpen={onOpen} />
          ))}
          {count < list.length
            ? <svg ref={more} width="1" height="1" aria-hidden="true" />
            : <Text type="supporting" color="secondary" justify="center">{`That is every story ${topic === "All" || topic === BLIND ? "" : `in ${topic} `}right now.`}</Text>}
        </VStack>
      </HStack>
    </Section>
  );
}

const Read = ({ reading, onRead, upNext, onOpen, onBack }) => {
  if (!reading) return <EmptyState title="Nothing open" description="Pick a story, or paste an article link above." actions={<Button label="Today's stories" onClick={onBack} />} />;
  return reading.request.article ? <Article reading={reading} onRead={onRead} /> : <Brief reading={reading} onRead={onRead} upNext={upNext} onOpen={onOpen} onBack={onBack} />;
};

// The reading column: narrow enough to read as an article.
const Column = ({ children }) => <VStack gap={5} maxWidth={660} style={{ flex: "1 1 min(480px, 100%)", minWidth: 0 }}>{children}</VStack>;

// Loaded wording inside the article text, and the plain words that replace it: highlighted, with the reason on hover.
const MARK_STYLE = { background: "color-mix(in srgb, var(--color-accent) 16%, transparent)", color: "inherit", borderRadius: 3, cursor: "help" };

const SLANT_NAME = { "-2": "Left", "-1": "Lean left", 0: "Neutral", 1: "Lean right", 2: "Right" };
const SLANT_OUTLET = { "-2": "a strongly left-leaning", "-1": "a slightly left-leaning", 1: "a slightly right-leaning", 2: "a strongly right-leaning" };
const ONE_OUTLET_SHOWN = 3;
const ADDED = { textDecoration: "underline", textDecorationThickness: 2, textUnderlineOffset: 4, textDecorationColor: "var(--color-accent)" }; // a passage a slanted version added
const count = (n, noun) => `${n} ${noun}${n === 1 ? "" : "s"}`;

// One sentence of the rewrite. With `isOn`, its background says which side's outlets reported it and
// hovering names them; the text itself never moves.
function Sentence({ s, articles, isOn }) {
  const mix = sourceMix(s.sources, articles);
  const names = s.sources.map((n) => articles[n].outlet).join(" · ");
  const note = mix.only ? `Only ${names} reported this` : s.sources.length === articles.length ? `All ${articles.length} outlets reported this` : `${s.sources.length} of ${articles.length} outlets: ${names}`;
  const style = isOn ? { background: tint(mix.lean), borderRadius: 3, textDecoration: mix.only ? "underline dotted" : undefined, textUnderlineOffset: "0.25em", cursor: "help" } : undefined;
  return <><Tooltip content={note} isEnabled={isOn} hasHoverIndication={false}><span style={style}>{s.text}</span></Tooltip>{" "}</>;
}

function Brief({ reading, onRead, upNext, onOpen, onBack }) {
  const [brief, setBrief] = useState(null);
  const [slants, setSlants] = useState(null); // null while they are written; {} when there are none
  const [slant, setSlant] = useState(0); // -2 left … 0 neutral … 2 right
  const [who, setWho] = useState(false);
  const seq = useRef(0);

  useEffect(() => {
    const my = ++seq.current;
    const mine = (set) => (value) => my === seq.current && set(value);
    setBrief(null);
    setSlants(null);
    setSlant(0);
    setWho(false);
    api("/brief", reading.request)
      .then((b) => {
        mine(setBrief)(b);
        // Versions saved before they said what they added and left out are shown, and asked for again.
        const current = b.slants && Object.values(b.slants).every((v) => v.added);
        if (b.slants) mine(setSlants)(b.slants);
        if (b.sentences && !current) api("/brief/slants", reading.request).then((r) => mine(setSlants)(r.slants)).catch(() => b.slants || mine(setSlants)({ failed: true }));
      })
      .catch(() => mine(setBrief)({ message: "The defacto server isn't running." }));
  }, [reading]);

  if (!brief) return <Loading label="Reading each outlet's article and rewriting them as one…" />;
  if (brief.message) return <EmptyState title={brief.message} description={reading.title} />;

  const all = brief.articles.length;
  const others = brief.others || [];
  const body = brief.sentences.filter((s) => s.body !== false);
  // Facts one outlet alone reported: the one picked as mattering most first, then asides, then the rest.
  const top = brief.sentences[brief.standout];
  const rank = (s) => (s === top ? 0 : s.body === false ? 1 : 2);
  const alone = all > 1 ? brief.sentences.filter((s) => s.sources.length === 1).sort((a, b) => rank(a) - rank(b)) : [];
  const shots = photos(brief.articles, slant);
  const hasSlants = !!slants && Object.keys(SLANT_OUTLET).every((k) => slants[k]);
  const version = slant && hasSlants ? { added: [], left_out: [], isOld: !slants[slant].added, ...slants[slant] } : null; // isOld: saved before versions said what they added and left out
  const openArticle = (a) => onRead(a.title || a.outlet, { article: a.url });
  return (
    <Section>
      <HStack hAlign="center">
        <Column>
          <VStack gap={2}>
            <HStack><Button size="sm" variant="ghost" label="← Today" onClick={onBack} /></HStack>
            <Text type="label" color="secondary">
              {`${others.length ? `Rewritten from ${all} of the ${all + others.length} outlets covering this` : `Rewritten from ${all} outlet${all === 1 ? "" : "s"}`} · ${minutes(body.reduce((n, s) => n + s.text.split(" ").length, 0))}`}
            </Text>
            <Heading level={2} type="display-3">{version ? version.headline : brief.headline}</Heading>
            <HStack gap={1} wrap="wrap" vAlign="center">
              {brief.articles.map((a) => <OutletToken key={a.url} a={a} onOpen={openArticle} />)}
            </HStack>
            {others.length > 0 && (
              <HStack gap={1} wrap="wrap" vAlign="center">
                <Text type="supporting" color="secondary">Also covering it, not in the rewrite:</Text>
                {others.map((a) => <OutletToken key={a.url} a={a} onOpen={openArticle} />)}
              </HStack>
            )}
            <Text type="supporting" color="secondary">Pick an outlet to read its own article here.</Text>
          </VStack>
          <Slider
            label="Who is telling it"
            description={slant && version
              ? `The same story, as ${SLANT_OUTLET[slant]} outlet might tell it. Written by Claude to show how a side slants a story${version.isOld ? "; the shaded words carry it." : `: ${count(version.loaded.length, "phrase")} reworded, ${count(version.added.length, "passage")} added, ${count(version.left_out.length, "fact")} left out.`}`
              : "Neutral, from what the outlets agree on. Slide to see the same story as the left or the right would tell it: what each rewords, adds and leaves out."}
            min={-2} max={2} step={1} value={slant} onChange={setSlant} valueDisplay="none"
            marks={[-2, -1, 0, 1, 2].map((value) => ({ value, label: SLANT_NAME[value] }))}
            isDisabled={!hasSlants}
            containerStyle={{ paddingInline: 14 }}
            disabledMessage={!slants ? "Writing the left and right versions…" : slants.failed ? "The server did not answer. Restart it, then reload." : "This rewrite is too short to reframe."}
          />
          {shots.length === 1 && <Photo src={shots[0].image} ratio={16 / 9} by={slant ? `${shots[0].outlet}, the photo ${shots[0].lean === "centre" ? "an outlet" : `a ${shots[0].lean}-rated outlet`} chose` : shots[0].outlet} />}
          {shots.length > 1 && (
            <VStack gap={1}>
              <div style={{ display: "grid", gridTemplateColumns: `repeat(${shots.length}, minmax(0, 1fr))`, gap: 8 }}>
                {shots.map((a) => <Photo key={a.image} src={a.image} ratio={4 / 3} by={`${a.outlet} (${a.lean})`} />)}
              </div>
              <Text type="supporting" color="secondary">The photo each side's outlets chose for this story. Slide left or right to see one side's.</Text>
            </VStack>
          )}
          {all === 1 && <Banner status="warning" title="No other outlet's coverage of this event was found" description="The brief below rests on one article." />}
          <Switch
            label="Show who reported what"
            description="Blue: only left-rated outlets reported the sentence. Red: only right-rated. Dotted line: one outlet alone. Hover a sentence for the names."
            size="sm" value={who && !version} onChange={setWho} isDisabled={!!version}
          />
          {version
            ? version.paragraphs.map((p, i) => (
              <Text key={i} as="p" type="large">
                {layers(p, version.loaded, version.added).map((piece, k) => {
                  if (!piece.loaded && !piece.added) return piece.text;
                  const style = { background: piece.loaded ? tint(slant / 2) : "transparent", color: "inherit", borderRadius: piece.added ? 0 : 3, ...(piece.added ? ADDED : {}) };
                  const word = <mark key={k} style={style}>{piece.text}</mark>;
                  return piece.added ? <Tooltip key={k} content="Added by this version. It is not in the outlets' reporting, and nobody checked it.">{word}</Tooltip> : word;
                })}
              </Text>
            ))
            : paragraphs(body).map((p, i) => (
              <Text key={i} as="p" type="large">{p.map((s, k) => <Sentence key={k} s={s} articles={brief.articles} isOn={who} />)}</Text>
            ))}
          {version && !version.isOld && (
            <Card padding={4} variant="muted">
              <VStack gap={3}>
                <VStack gap={1}>
                  <Heading level={3}>{`What the ${SLANT_NAME[slant].toLowerCase()} version did`}</Heading>
                  <Text type="supporting" color="secondary">
                    <mark style={{ background: tint(slant / 2), color: "inherit", borderRadius: 3 }}>Shaded</mark>{": reworded. "}
                    <mark style={{ background: "transparent", color: "inherit", ...ADDED }}>Underlined</mark>{": added, not from the outlets' reporting. Below: left out."}
                  </Text>
                </VStack>
                {version.left_out.length
                  ? <List>{version.left_out.map((t, i) => <ListItem key={i}><Text color="secondary" style={{ textDecoration: "line-through", textDecorationColor: "var(--color-border-emphasized)" }}>{t}</Text></ListItem>)}</List>
                  : <Text color="secondary">It left nothing out.</Text>}
              </VStack>
            </Card>
          )}
          {alone.length > 0 && !version && (
            <Card padding={4} variant="muted">
              <VStack gap={3}>
                <Heading level={3}>Only one outlet reported</Heading>
                {alone.slice(0, ONE_OUTLET_SHOWN).map((s, i) => (
                  <VStack key={i} gap={1}>
                    <Text>{s.text}</Text>
                    <HStack><OutletToken a={brief.articles[s.sources[0]]} onOpen={openArticle} /></HStack>
                  </VStack>
                ))}
                {alone.length > ONE_OUTLET_SHOWN && (
                  <Text type="supporting" color="secondary">{`And ${alone.length - ONE_OUTLET_SHOWN} more: switch on “Show who reported what” and look for the dotted lines.`}</Text>
                )}
              </VStack>
            </Card>
          )}
          <Text type="supporting" color="secondary">Written by Claude from the articles listed. Facts as the outlets state them, not checked.</Text>
          {upNext && (
            <VStack gap={2}>
              <Text type="label" color="secondary">Up next</Text>
              <ClickableCard label={upNext.title} padding={0} onClick={() => onOpen(upNext)}>
                <HStack gap={0} vAlign="stretch">
                  {upNext.image && <VStack width={200} style={{ flex: "none" }}><Photo src={upNext.image} ratio={4 / 3} /></VStack>}
                  <VStack gap={2} padding={4} hAlign="start">
                    <Text type="label" color="secondary">{upNext.topic}</Text>
                    <Heading level={3}>{upNext.title}</Heading>
                    {upNext.hook && <Text type="supporting" color="secondary" maxLines={2}>{`Only ${upNext.hook.by} reported: ${upNext.hook.text}`}</Text>}
                  </VStack>
                </HStack>
              </ClickableCard>
            </VStack>
          )}
        </Column>
      </HStack>
    </Section>
  );
}

// Where one article sits from left to right: a short track with the middle marked and a dot at its lean (-2..2).
function LeanMeter({ value }) {
  const at = 6 + ((Math.max(-2, Math.min(2, value)) + 2) / 4) * 108;
  return (
    <svg width="120" height="14" role="img" aria-label={`Lean ${value > 0 ? "+" : ""}${value} on a scale from -2, left, to +2, right`} style={{ flex: "none" }}>
      <line x1="6" y1="7" x2="114" y2="7" stroke="var(--color-border-emphasized)" strokeWidth="2" strokeLinecap="round" />
      <line x1="60" y1="2" x2="60" y2="12" stroke="var(--color-border-emphasized)" />
      <circle cx={at} cy="7" r="5" fill={Math.abs(value) < 0.25 ? DOT_COLOR.centre : value < 0 ? DOT_COLOR.left : DOT_COLOR.right} />
    </svg>
  );
}

// The article's readings, pinned to the top of the page while it is read.
function Meter({ article, lean, rating, isQuick }) {
  const tilt = lean && [lean.economic, lean.social].filter((v) => v != null);
  const share = (v) => `${Math.round(v * 100)}%`;
  const loaded = lean?.loaded ?? (rating?.own ? rating.flagged / rating.own : null);
  const stat = (label, value, tip) => (
    <Tooltip content={tip}>
      <VStack gap={0}>
        <Text type="supporting" color="secondary">{label}</Text>
        <Text weight="semibold">{value}</Text>
      </VStack>
    </Tooltip>
  );
  return (
    <HStack gap={5} vAlign="center" wrap="wrap" padding={[3, 0]} style={{ position: "sticky", top: 0, zIndex: 2, background: "var(--color-background-body)", borderBottom: "1px solid var(--color-border)" }}>
      {article.outlet && <OutletToken a={article} />}
      <VStack gap={0}>
        <Text type="supporting" color="secondary">Lean</Text>
        {tilt?.length ? <HStack gap={2} vAlign="center"><LeanMeter value={Math.round((tilt.reduce((a, b) => a + b, 0) / tilt.length) * 100) / 100} /><Text weight="semibold">{leanWords(lean)}</Text></HStack>
          // Claude answered with no lean on either axis (a straight report: `summary` says why), or could not be reached (`message`).
          : !lean ? <Text color="secondary">estimating…</Text>
          : lean.label ? <Text color="secondary">{leanWords(lean)}</Text>
          : lean.message ? <Text color="secondary">not available right now</Text>
          : <Tooltip content={lean.summary || "Claude found no lean on either axis."}><Text weight="semibold">no clear lean</Text></Tooltip>}
      </VStack>
      {lean?.local_label && stat("Our model", leanWords({ label: lean.local_label }), "A second opinion from a model that runs on this machine, with no Claude call. It reads each paragraph with outlet names hidden. It is right about an outlet's side more often than about one article.")}
      {stat("Loaded wording", loaded == null ? (isQuick ? "counting…" : "too short to say") : share(loaded), "The share of the writer's own sentences that defacto's bias model flags as loaded wording. Quotes are left out.")}
      {lean?.opinion != null && stat("Opinion", share(lean.opinion), "The share of the writer's own sentences that defacto's second model does not label plain fact.")}
    </HStack>
  );
}

const markNote = (m) => [m.types.map((t) => t.label).join(", ") || "Loaded wording", m.types[0]?.why, m.neutral && `Neutral: “${m.neutral}”`].filter(Boolean).join(". ");

// One outlet's article, read here: its own text in its own paragraphs, loaded wording marked.
function Article({ reading, onRead }) {
  const url = reading.request.article;
  const [data, setData] = useState(null);
  const [lean, setLean] = useState(null);
  const [wording, setWording] = useState("written"); // the outlet's own words, or loaded wording swapped for plain words
  const [marked, setMarked] = useState(true); // highlight the loaded wording, or the words that replaced it
  const seq = useRef(0);

  useEffect(() => {
    const my = ++seq.current;
    setData(null);
    setLean(null);
    // The text first, so reading starts at once; the marks follow when the analysis is done.
    const show = (d) => my === seq.current && setData((old) => (d.message && old && !old.message ? { ...old, quick: false } : d));
    api("/article", { url, quick: true }).then(show).catch(() => my === seq.current && setData({ message: "The defacto server isn't running." }))
      .then(() => api("/article", { url })).then(show).catch(() => {});
    // An article the reader opened: estimate its lean and add it to their history.
    api("/lean", { url }).then((l) => my === seq.current && setLean(l)).catch(() => {});
  }, [url]);

  if (!data) return <Loading label="Fetching the article…" />;
  if (data.message) return (
    <EmptyState title={data.message} description={url} actions={<>
      {reading.back && <Button label="← Back to the story" onClick={() => onRead(reading.back.title, reading.back.request)} />}
      <Button variant="primary" label="Open it at the outlet" href={url} target="_blank" />
    </>} />
  );

  const { article, analysis } = data;
  const own = (s) => s.marks.filter((m) => !m.quoted);
  const found = analysis.sentences.reduce((n, s) => n + own(s).length, 0);
  const swaps = analysis.sentences.reduce((n, s) => n + own(s).filter((m) => m.neutral != null).length, 0);
  const isNeutral = !data.quick && wording === "neutral";
  const isMarked = !data.quick && marked;
  return (
    <Section>
      <HStack hAlign="center">
        <Column>
          <VStack gap={2}>
            {reading.back && <HStack><Button size="sm" variant="ghost" label="← Back to the story" onClick={() => onRead(reading.back.title, reading.back.request)} /></HStack>}
            <HStack><Link href={article.url} isExternalLink color="secondary" type="supporting">Read it at the outlet</Link></HStack>
            <Heading level={2} type="display-3">{article.title}</Heading>
          </VStack>
          <Meter article={article} lean={lean} rating={data.quick ? null : analysis.rating} isQuick={data.quick} />
          {article.image && <Photo src={article.image} ratio={16 / 9} by={article.outlet} />}
          <HStack gap={4} vAlign="center" hAlign="between" wrap="wrap">
            <VStack gap={2} style={{ flex: "1 1 280px" }}>
              <HStack gap={4} vAlign="center" wrap="wrap">
                <SegmentedControl label="How it is worded" value={isNeutral ? "neutral" : "written"} onChange={setWording} isDisabled={data.quick}>
                  <SegmentedControlItem value="written" label="As written" />
                  <SegmentedControlItem value="neutral" label="Neutral" />
                </SegmentedControl>
                <Switch label="Mark loaded wording" value={isMarked} onChange={setMarked} isDisabled={data.quick} />
              </HStack>
              <Text type="supporting" color="secondary">
                {data.quick ? "Finding the loaded wording…" : isNeutral
                  ? `${count(swaps, "loaded word")} or phrases reworded${isMarked ? ". Hover one for the outlet's own words" : ""}. Quotes are left as said.`
                  : isMarked ? `${count(found, "loaded word")} or phrases marked. Hover one for the reason.` : "The article as the outlet wrote it."}
              </Text>
            </VStack>
            {!reading.back && <Button size="sm" label="Read the rewrite from several outlets" onClick={() => onRead(article.title, { url })} />}
          </HStack>
          {data.paragraphs.map((ids, i) => (
            <Text key={i} as="p" type="large">
              {ids.map((id) => {
                const s = analysis.sentences[id];
                return segments(s.text, isNeutral || isMarked ? own(s) : []).map((piece, k) => {
                  if (!piece.mark) return piece.text;
                  // Neutral: the outlet's loaded words give way to plain ones; a mark with no safe rewording stays as written.
                  const swap = isNeutral && piece.mark.neutral != null;
                  const words = swap ? piece.mark.neutral || " " : piece.text;
                  if (!isMarked) return words;
                  return (
                    <Tooltip key={`${id}-${k}`} content={swap ? `The outlet wrote: “${piece.text}”` : markNote(piece.mark)}>
                      <mark style={MARK_STYLE}>{words}</mark>
                    </Tooltip>
                  );
                }).concat(" ");
              })}
            </Text>
          ))}
          {lean?.label && (
            <Card padding={4} variant="muted">
              <VStack gap={1}>
                <Text weight="semibold">{`This article ${lean.label === "centre" ? "shows no clear lean" : leanWords(lean)}`}</Text>
                <Text type="supporting" color="secondary">{`${lean.summary} Estimated from its text with outlet names hidden. Added to your chart.`.trim()}</Text>
              </VStack>
            </Card>
          )}
        </Column>
      </HStack>
    </Section>
  );
}

const DOT_COLOR = { left: "var(--color-data-categorical-blue)", centre: "var(--color-data-neutral)", right: "var(--color-data-categorical-red)" };

function Chart() {
  const [data, setData] = useState(null);
  // Which reading goes on which axis; `z` (depth) is null for a flat chart. Kept between visits.
  const [plot, setPlot] = useState(() => {
    try { const kept = JSON.parse(localStorage.getItem("defacto.chart.2")); if (METRICS[kept.x] && METRICS[kept.y] && (kept.z == null || METRICS[kept.z])) return kept; } catch { /* nothing kept */ }
    return PRESETS[0];
  });
  const choose = (next) => { setPlot(next); try { localStorage.setItem("defacto.chart.2", JSON.stringify(next)); } catch { /* private mode */ } };
  const [kind, setKind] = useState("all"); // which of an outlet's articles count: all, news reports, opinion pieces
  const [margins, setMargins] = useState(false);
  const load = useCallback(() => api(kind === "all" ? "/chart" : `/chart?kind=${kind}`).then(setData).catch(() => setData({ error: true })), [kind]);
  useEffect(() => { load(); }, [load]);

  if (!data) return <Loading label="Loading the chart…" />;
  if (data.error) return <EmptyState title="The defacto server isn't running." description="Start it, then reload this page." />;
  const { agreement, agreement_local: own } = data;
  const keys = [plot.x, plot.y, plot.z].filter(Boolean);
  const whole = (o) => keys.every((k) => o[k] != null);
  const outlets = plottable(data.outlets, plot.x, plot.y).filter(whole);
  const about = `Across: ${METRICS[plot.x].about}. Up: ${METRICS[plot.y].about}.${plot.z ? ` In depth: ${METRICS[plot.z].about}. Drag to turn it.` : ""}`;
  const preset = PRESETS.find((p) => p.x === plot.x && p.y === plot.y && p.z === plot.z);
  // One reading per axis: a reading already on another axis cannot be picked again.
  const axis = (key, label, none) => (
    <Selector label={label} size="sm" width="100%" value={plot[key] ?? "none"} onChange={(value) => choose({ ...plot, [key]: value === "none" ? null : value })}
      options={[...(none ? [{ value: "none", label: none }] : []), ...Object.entries(METRICS).map(([value, m]) => ({ value, label: m.label, disabled: value !== plot[key] && keys.includes(value) }))]} />
  );
  const thin = data.outlets.filter((o) => !outlets.includes(o)).map((o) => o.outlet);
  // The reader's dot, the mean of what they read, wherever it has a value on every chosen axis (it has none for story choice).
  const you = data.reader && keys.every((k) => data.reader[k] != null) ? data.reader : null;
  return (
    <VStack gap={0}>
      <Section dividers={["bottom"]}>
        <VStack gap={3}>
          <VStack gap={1}>
            <Heading level={2}>Where outlets write from</Heading>
            <Text type="supporting" color="secondary">{about} Dot colour is the outlet's published AllSides rating (blue left, grey centre, red right), for comparison only. Estimates from a few articles each, not measurements: point at a dot to see the range its true place is likely in. {you ? "Your dot is the average of every article you read." : ""}</Text>
          </VStack>
          <HStack style={{ overflowX: "auto", scrollbarWidth: "none" }}>
            <VStack style={{ flex: "none" }}>
              <SegmentedControl label="Ready-made charts" size="sm" value={preset?.name ?? ""} onChange={(name) => choose(PRESETS.find((p) => p.name === name))}>
                {PRESETS.map((p) => <SegmentedControlItem key={p.name} value={p.name} label={p.name} />)}
              </SegmentedControl>
            </VStack>
          </HStack>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 200px))", gap: 12 }}>
            {axis("x", "Across")}
            {axis("y", "Up")}
            {axis("z", "Depth (3D)", "None, flat")}
          </div>
          <HStack gap={5} wrap="wrap" vAlign="end">
            <SegmentedControl label="Which articles count" size="sm" value={kind} onChange={setKind}>
              <SegmentedControlItem value="all" label="All" />
              <SegmentedControlItem value="news" label="News reports" />
              <SegmentedControlItem value="opinion" label="Opinion pieces" />
            </SegmentedControl>
            {!plot.z && <Switch label="How sure, for every outlet" size="sm" value={margins} onChange={setMargins} />}
          </HStack>
          {kind !== "all" && <Text type="supporting" color="secondary">An opinion piece is one its outlet files under opinion, or one where at least half of the writer's own sentences are not plain fact. Everything else counts as a news report.</Text>}
          {outlets.length ? (plot.z ? <LeanChart3D outlets={outlets} reader={you} x={plot.x} y={plot.y} z={plot.z} label="Outlets and you" /> : <LeanChart outlets={outlets} reader={you} x={plot.x} y={plot.y} isMarginShown={margins} />) : <EmptyState isCompact title="No outlet articles scored yet" description="Run: uv run --env-file .env python -m factsfirst.feeds" />}
          {thin.length > 0 && <Text type="supporting" color="secondary">{`Not plotted, too few scored articles: ${thin.join(", ")}.`}</Text>}
          {agreement?.n >= 5 && (
            <Text>{`A check on the lean: read from the text alone, with outlet names hidden, ${agreement.agree} of ${agreement.n} outlets land on the side AllSides rates them (left, centre or right). ${agreement.opposite} land${agreement.opposite === 1 ? "s" : ""} on the opposite side.`}</Text>
          )}
          {own?.n >= 5 && (
            <Text>{`The same check on defacto's own model, which runs on this machine without Claude: ${own.agree} of ${own.n} outlets on their rated side, ${own.opposite} on the opposite side. Its calibration was fitted on these outlets, so read it as a little flattering.`}</Text>
          )}
        </VStack>
      </Section>
    </VStack>
  );
}

// The reader's own history: every article they opened as a dot in three dimensions, then the list itself.
function History() {
  const [data, setData] = useState(null);
  const [settings, setSettings] = useState(null);
  const load = useCallback(() => api("/chart").then(setData).catch(() => setData({ error: true })), []);
  useEffect(() => { load(); api("/settings").then(setSettings).catch(() => {}); }, [load]);

  if (!data) return <Loading label="Loading your reading…" />;
  if (data.error) return <EmptyState title="The defacto server isn't running." description="Start it, then reload this page." />;
  const { reader, articles } = data;
  // An article with no clear lean sits on the middle line; one the wording models could not score is left out.
  const dots = articles.filter((a) => a.loaded != null && a.opinion != null).map((a) => ({ ...a, id: a.url, tilt: a.tilt ?? 0 }));
  const you = reader && ["tilt", "loaded", "opinion"].every((k) => reader[k] != null) ? reader : null;
  return (
    <VStack gap={0}>
      <Section dividers={["bottom"]}>
        <VStack gap={3}>
          <VStack gap={1}>
            <Heading level={2}>Where you read</Heading>
            <Text type="supporting" color="secondary">Each dot is one article you opened: point at one to see its headline and outlet. Across: how far it leans, estimated from its text with outlet names hidden; an article with no clear lean sits on the middle line. Up: its share of loaded wording. In depth: its share of opinion. Dot colour is the outlet's published AllSides rating. Drag to turn it.</Text>
          </VStack>
          {dots.length ? <LeanChart3D outlets={dots} reader={you} x="tilt" y="loaded" z="opinion" label="The articles you read and your average" isNamed={false} /> : <EmptyState isCompact title="Nothing read yet" description="Read news articles with the extension installed, or paste a link above." />}
          {reader
            ? <Text>{`Your dot is the average of what you read: ${reader.scored} article${reader.scored === 1 ? "" : "s"} showed a lean, of ${reader.n} read in all.`}</Text>
            : <Text color="secondary">You have no dot yet: read news articles with the extension installed, or paste a link above.</Text>}
        </VStack>
      </Section>
      <Section>
        <VStack gap={3}>
          <HStack hAlign="between" vAlign="center">
            <Heading level={3}>What you read</Heading>
            <Button size="sm" label="Delete my history" isDisabled={!articles.length} onClick={() => api("/history", undefined, "DELETE").then(load)} />
          </HStack>
          <Switch
            label="Add every news article I open"
            description="With the extension installed, each article you open at a known outlet gets a lean estimate and joins this list. The list stays in a file on this computer; the article's text goes to Claude for the estimate."
            value={!!settings?.background}
            onChange={(on) => api("/settings", { background: on }).then(setSettings)}
          />
          {ratingPattern(articles).map((line) => <Banner key={line} status="info" title={line} description={`From the 1 to 5 ratings you gave before seeing defacto's marks. Shown from ${RATED_MIN} rated articles on a side; with this few, a rough reading.`} />)}
          <List hasDividers>
            {[...articles].reverse().map((a) => (
              <ListItem
                key={a.url}
                align="first-line"
                label={<Link href={a.url} isExternalLink color="primary">{a.title || a.url}</Link>}
                description={<Text type="supporting" color="secondary">{a.yours ? `${a.outlet} · bias rating: you ${a.yours}, defacto ${a.defacto}` : a.outlet}</Text>}
                endContent={<Token size="sm" color={LEAN_TOKEN[a.label] || "default"} label={a.label && a.label !== "centre" ? `leans ${a.label}` : a.at_lean ? "no clear lean" : "not scored"} />}
              />
            ))}
          </List>
        </VStack>
      </Section>
    </VStack>
  );
}

const SURFACE_NAME = { "news.google.com": "Google News", "x.com": "X", "reddit.com": "Reddit", "facebook.com": "Facebook", "news.yahoo.com": "Yahoo News", "msn.com": "MSN", "bing.com": "Bing", "youtube.com": "YouTube", "linkedin.com": "LinkedIn", "flipboard.com": "Flipboard", "threads.net": "Threads", "bsky.app": "Bluesky" };

function MixRow({ title, note, split, children }) {
  const p = shares(split);
  return (
    <VStack gap={2}>
      <HStack hAlign="between" vAlign="end" gap={4} wrap="wrap">
        <Text weight="semibold">{title}</Text>
        <Text type="supporting" color="secondary">{p.n ? `${p.left}% left · ${p.centre}% centre · ${p.right}% right · ${p.n} headlines` : "nothing yet"}</Text>
      </HStack>
      <SplitBar split={split} />
      {note && <Text type="supporting" color="secondary">{note}</Text>}
      {children}
    </VStack>
  );
}

// What the feeds that choose for the reader put on their screen, against what the outlets published.
function Feeds() {
  const [data, setData] = useState(null);
  useEffect(() => { api("/served").then(setData).catch(() => setData({ error: true })); }, []);

  if (!data) return <Loading label="Loading your feeds…" />;
  if (data.error) return <EmptyState title="The defacto server isn't running." description="Start it, then reload this page." />;
  return (
    <Section>
      <HStack hAlign="center">
        <VStack gap={6} maxWidth={760} style={{ flex: "1 1 min(480px, 100%)", minWidth: 0 }}>
          <VStack gap={2}>
            <Heading level={2}>What your feeds choose for you</Heading>
            <Text color="secondary">
              An outlet's RSS feed is its own list of new articles: everyone gets the same list, in the order it was published. Google News, X, Reddit and others pick and order news for you. With the extension installed, defacto notes which outlets' headlines those feeds put on your screen, and compares the mix with what the outlets published.
            </Text>
          </VStack>
          {data.surfaces.length === 0 && (
            <Banner status="info" title="No feed seen yet" description="Open news.google.com, x.com or reddit.com with the extension installed and scroll as you normally do. Then come back here." />
          )}
          {data.surfaces.map((f) => (
            <MixRow key={f.surface} title={`${SURFACE_NAME[f.surface] || f.surface} showed you`} split={f.split} note={steer(f, data.published) || `Too few headlines to say anything yet: ${f.n} seen, ${SERVED_MIN} needed.`}>
              <HStack gap={1} wrap="wrap">
                {f.outlets.map(([name, n]) => <Token key={name} size="sm" label={`${name} ${n}`} />)}
              </HStack>
            </MixRow>
          ))}
          <MixRow title={`What ${data.outlets || "the"} outlets published`} split={data.published} note="Every headline in the last three days from the outlets defacto follows by RSS: a list defacto chose, not all of the news. A different list would give a different mix. The same for every reader." />
          <MixRow title="What you opened" split={data.opened} note="Articles in your reading history, by the rating of their outlet." />
          <Text type="supporting" color="secondary">
            Left, centre and right here are the outlets' published AllSides ratings, not a reading of each headline. Only the outlet and headline of links to known news outlets are kept, in a file on this computer. Switch it off under Chart.
          </Text>
        </VStack>
      </HStack>
    </Section>
  );
}
