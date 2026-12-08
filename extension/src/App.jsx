import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { Layout, LayoutContent, LayoutFooter, LayoutHeader } from "@astryxdesign/core/Layout";
import { List, ListItem } from "@astryxdesign/core/List";
import { Section } from "@astryxdesign/core/Section";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Switch } from "@astryxdesign/core/Switch";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { Tooltip } from "@astryxdesign/core/Tooltip";
import { VStack } from "@astryxdesign/core/VStack";
import { useCallback, useEffect, useRef, useState } from "react";
import { activeTab, analyze, health, START_COMMAND, toContent } from "./api.js";
import { OPINION_LABEL, OpinionBar } from "./OpinionBar.jsx";

const loadTab = async (tabId) => (await chrome.storage.session.get(`tab:${tabId}`))[`tab:${tabId}`];
const sameUrl = (a, b) => a?.split("#")[0] === b?.split("#")[0];
const saveTab = (tabId, value) => chrome.storage.session.set({ [`tab:${tabId}`]: value });

export function App() {
  const [phase, setPhase] = useState("loading"); // idle | loading | done | offline | no-article | error
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [engine, setEngine] = useState("local");
  const [factsFirst, setFactsFirst] = useState(true);
  const [neutralWording, setNeutralWording] = useState(false);
  const [pasted, setPasted] = useState("");
  const [keys, setKeys] = useState({ llm: false, jev: false });
  const [notice, setNotice] = useState(null);
  const [applyTick, setApplyTick] = useState(0);
  const tabRef = useRef(null);
  const fromPage = useRef(false);
  // Each run takes a number; a reply for an older run (tab switched, engine flipped) is dropped.
  const seq = useRef(0);

  const run = useCallback(async (source, useEngine, fallbackNotice = null) => {
    const my = ++seq.current;
    const stale = () => my !== seq.current;
    setPhase("loading");
    setNotice(fallbackNotice);
    const h = await health();
    if (stale()) return;
    if (!h) return setPhase("offline");
    setKeys(h);
    try {
      const tab = await activeTab();
      tabRef.current = tab?.id ?? null;
      fromPage.current = !source;
      let input = source;
      if (!input) {
        const ex = tab?.id ? await toContent(tab.id, { type: "extract" }).catch(() => null) : null;
        if (stale()) return;
        if (!ex || ex.error) return setPhase("no-article");
        input = ex;
      }
      const res = await analyze({ ...input, engine: useEngine });
      // Tie the result to its tab even if the user has moved on; it shows when they come back.
      if (tab?.id) await saveTab(tab.id, { url: tab.url, result: res, engine: useEngine, fromPage: !source });
      if (stale()) return;
      setResult(res);
      setPhase("done");
    } catch (e) {
      if (stale()) return;
      if (e.kind === "offline") return setPhase("offline");
      if (e.kind === "empty") return setPhase("no-article");
      if (e.kind === "jev") {
        setEngine("local");
        return run(source, "local", `Jev unavailable (${e.message}). Showing the local model instead.`);
      }
      setError(e.message);
      setPhase("error");
    }
  }, []);

  // Show a tab's saved analysis, if it has one for its current URL.
  const show = useCallback(async (tab) => {
    seq.current++; // drop the reply of a run for another tab (it still saves to its own tab)
    tabRef.current = tab?.id ?? null;
    const saved = tab?.id && (await loadTab(tab.id));
    if (saved && sameUrl(saved.url, tab.url)) {
      fromPage.current = saved.fromPage;
      setEngine(saved.engine);
      setResult(saved.result);
      setNotice(null);
      setPhase("done");
      setApplyTick((t) => t + 1);
      return true;
    }
    setResult(null);
    setNotice(null);
    setPhase("idle");
    return false;
  }, []);

  // First open: show this tab's saved analysis, or analyze the page.
  // An analysis stays with its tab until the tab goes to another URL or the user re-runs it.
  useEffect(() => {
    activeTab().then(async (tab) => {
      if (await show(tab)) return;
      // Opened from "Analyze selection": the panel may mount after the selection was stored.
      const { selection } = await chrome.storage.session.get("selection");
      if (selection && Date.now() - selection.at < 5000) {
        chrome.storage.session.remove("selection");
        run({ title: "", text: selection.text }, "local");
      } else run(null, "local");
    });
    const onActivated = ({ tabId }) => chrome.tabs.get(tabId).then(show);
    const onUpdated = (tabId, info, tab) => {
      if (info.url) {
        if (tabId === tabRef.current) show(tab); // a new URL has no saved analysis: idle
      } else if (info.status === "complete" && tabId === tabRef.current) {
        setApplyTick((t) => t + 1); // same page reloaded: put the highlights back
      }
    };
    const onRemoved = (tabId) => chrome.storage.session.remove(`tab:${tabId}`);
    chrome.tabs.onActivated.addListener(onActivated);
    chrome.tabs.onUpdated.addListener(onUpdated);
    chrome.tabs.onRemoved.addListener(onRemoved);
    return () => {
      chrome.tabs.onActivated.removeListener(onActivated);
      chrome.tabs.onUpdated.removeListener(onUpdated);
      chrome.tabs.onRemoved.removeListener(onRemoved);
    };
  }, [run, show]);

  // "Analyze selection" from the right-click menu.
  useEffect(() => {
    const onChange = (changes, area) => {
      const sel = area === "session" && changes.selection?.newValue;
      if (sel) {
        chrome.storage.session.remove("selection");
        run({ title: "", text: sel.text }, engine);
      }
    };
    chrome.storage.onChanged.addListener(onChange);
    return () => chrome.storage.onChanged.removeListener(onChange);
  }, [run, engine]);

  // Mirror the result and toggles onto the page.
  useEffect(() => {
    if (phase !== "done" || !tabRef.current) return;
    toContent(tabRef.current, { type: "apply", result, factsFirst, neutralWording })
      .then((r) => {
        if (!fromPage.current || !r || r.located === r.total) return;
        setNotice(
          r.located
            ? `Found ${r.located} of ${r.total} sentences on the page; highlights cover those.`
            : "Couldn't find the article text on the page, so nothing is highlighted or blurred.",
        );
      })
      .catch(() => {});
  }, [phase, result, factsFirst, neutralWording, applyTick]);

  const scrollTo = (sentenceId) =>
    tabRef.current && toContent(tabRef.current, { type: "scrollTo", sentenceId }).catch(() => {});

  const switchEngine = (value) => {
    setEngine(value);
    run(null, value);
  };

  return (
    <Layout
      height="fill"
      header={
        <LayoutHeader hasDivider>
          <HStack gap={2} vAlign="center" hAlign="between" paddingInline={4} paddingBlock={3}>
            <Heading level={1} type="display-3">Facts First</Heading>
            <SegmentedControl label="Classifier" size="sm" value={engine} onChange={switchEngine}>
              <SegmentedControlItem value="local" label="Local" />
              <SegmentedControlItem value="jev" label="Jev" />
            </SegmentedControl>
          </HStack>
        </LayoutHeader>
      }
      content={
        <LayoutContent>
          {notice && (
            <Section padding={3}>
              <Banner status="warning" title={notice} isDismissable onDismiss={() => setNotice(null)} />
            </Section>
          )}
          {phase === "loading" && <Loading />}
          {phase === "idle" && (
            <EmptyState
              title="New page"
              description="Analyze it to see its claims before its framing."
              actions={<Button variant="primary" label="Analyze this page" onClick={() => run(null, engine)} />}
            />
          )}
          {phase === "offline" && (
            <EmptyState
              title="The analysis server isn't running"
              description={`Start it in a terminal: ${START_COMMAND}`}
              actions={<Button variant="primary" label="Try again" onClick={() => run(null, engine)} />}
            />
          )}
          {phase === "error" && (
            <EmptyState
              title="Something went wrong"
              description={error || "The server returned an error."}
              actions={<Button label="Try again" onClick={() => run(null, engine)} />}
            />
          )}
          {phase === "no-article" && (
            <Section>
              <VStack gap={4}>
                <EmptyState
                  isCompact
                  title="Couldn't find an article on this page"
                  description="Paywalled or script-heavy pages sometimes hide the text. Paste it below, or select text on the page and right-click ‘Analyze selection’."
                />
                <TextArea label="Article text" rows={8} value={pasted} onChange={setPasted} placeholder="Paste the article here" />
                <Button
                  variant="primary"
                  label="Analyze pasted text"
                  isDisabled={!pasted.trim()}
                  onClick={() => run({ title: "", text: pasted }, engine)}
                />
              </VStack>
            </Section>
          )}
          {phase === "done" && result && <Result result={result} hasLlm={keys.llm} onScroll={scrollTo} />}
        </LayoutContent>
      }
      footer={
        phase === "done" && (
          <LayoutFooter hasDivider>
            <VStack gap={3} paddingInline={4} paddingBlock={3}>
              <Button label="Re-analyze this page" size="sm" onClick={() => run(null, engine)} />
              <Switch
                label="Facts first"
                description="Blur the article until you choose to read it."
                labelSpacing="spread"
                value={factsFirst}
                onChange={setFactsFirst}
              />
              <Switch
                label="Neutral wording"
                description="Swap loaded words on the page; hover to see the original."
                labelSpacing="spread"
                value={neutralWording}
                onChange={setNeutralWording}
                isDisabled={!keys.llm}
                disabledMessage="Needs a Claude key on the server (OPENROUTER_API_KEY in .env)."
              />
            </VStack>
          </LayoutFooter>
        )
      }
    />
  );
}

function Loading() {
  return (
    <Section>
      <VStack gap={4}>
        <Text type="supporting" color="secondary">Reading the article…</Text>
        {[0, 1, 2, 3, 4].map((i) => (
          <Skeleton key={i} index={i} height={i === 0 ? 40 : 20} />
        ))}
      </VStack>
    </Section>
  );
}

function Result({ result, hasLlm, onScroll }) {
  const { headline, sentences, claims, disagreements } = result;
  const aiOnly = result.ai_only || [];
  const byId = Object.fromEntries(sentences.map((s) => [s.id, s]));
  // Mostly-quote sentences are the speaker's words: listed last, not counted as the outlet's.
  const isQuote = (s) => (s.quoted ?? 0) >= 0.6;
  const loaded = sentences
    .filter((s) => s.loaded.length)
    .sort((a, b) => isQuote(a) - isQuote(b) || b.biased_prob - a.biased_prob);
  const own = sentences.filter((s) => !isQuote(s));
  const opinionCount = own.filter((s) => s.opinion !== "factual").length;
  const quoteCount = sentences.length - own.length;
  const sourcing = result.sourcing;

  return (
    <VStack gap={0}>
      <Section dividers={["bottom"]}>
        <VStack gap={2}>
          <Text type="label" color="secondary">Headline</Text>
          <Heading level={2}>{headline.neutral || headline.original || "Selected text"}</Heading>
          {headline.neutral && headline.original && (
            <Text color="secondary" hasStrikethrough>{headline.original}</Text>
          )}
        </VStack>
      </Section>

      <Section dividers={["bottom"]}>
        <VStack gap={3}>
          <VStack gap={1}>
            <Heading level={3}>Claims in this article</Heading>
            <Text type="supporting" color="secondary">Claims as stated in the article, not checked for truth.</Text>
          </VStack>
          {claims ? (
            <List hasDividers>
              {claims.map((c, i) => (
                <ListItem
                  key={i}
                  label={<Text>{c.text}</Text>}
                  align="first-line"
                  startContent={<Text type="label" color="secondary" hasTabularNumbers>{String(i + 1)}</Text>}
                  onClick={() => onScroll(c.source_ids[0])}
                  description={
                    disagreements.some((d) => c.source_ids.includes(d)) ? (
                      <Text type="supporting" color="accent">Built from a sentence the model flags as loaded</Text>
                    ) : undefined
                  }
                />
              ))}
            </List>
          ) : (
            <Banner
              status="info"
              title={hasLlm ? "No claims returned" : "Claims need an Anthropic key"}
              description={hasLlm ? undefined : "Set OPENROUTER_API_KEY in .env where the server runs. The classifier results below work without it."}
            />
          )}
        </VStack>
      </Section>

      <Section dividers={["bottom"]}>
        <VStack gap={3}>
          <Heading level={3}>How it's written</Heading>
          <HStack gap={2} vAlign="end">
            <Text type="display-2" hasTabularNumbers>{String(opinionCount)}</Text>
            <Text color="secondary">{`of ${own.length} sentences in the writer's own words carry opinion or framing`}</Text>
          </HStack>
          {quoteCount > 0 && (
            <Text type="supporting" color="secondary">
              {`${quoteCount} more ${quoteCount === 1 ? "is" : "are"} mostly quotes: the speaker's words, not counted here.`}
            </Text>
          )}
          <OpinionBar sentences={sentences} onSelect={(s) => onScroll(s.id)} />
          {sourcing &&
            (sourcing.one_sided ? (
              <Banner status="warning" title="One-sided sourcing" description={sourcing.summary} />
            ) : (
              <Text type="supporting" color="secondary">{`Sourcing: ${sourcing.summary}`}</Text>
            ))}
          {result.truncated && (
            <Text type="supporting" color="secondary">Long article: only the first 150 sentences were analyzed.</Text>
          )}
        </VStack>
      </Section>

      <Section dividers={disagreements.length || aiOnly.length ? ["bottom"] : undefined}>
        <VStack gap={3}>
          <VStack gap={1}>
            <Heading level={3}>Loaded sentences</Heading>
            <Text type="supporting" color="secondary">
              Highlighted words pushed the bias model's score up the most. Words inside quotes are grey: the speaker's, never reworded.
            </Text>
          </VStack>
          {loaded.length ? (
            <List hasDividers>
              {loaded.map((s) => (
                <ListItem
                  key={s.id}
                  align="first-line"
                  label={<LoadedSentence sentence={s} />}
                  description={s.bias?.length ? <BiasTags bias={s.bias} /> : undefined}
                  endContent={
                    isQuote(s) ? (
                      <Badge label="Quote" />
                    ) : (
                      <Text type="label" color="secondary" hasTabularNumbers>{`${Math.round(s.biased_prob * 100)}%`}</Text>
                    )
                  }
                  onClick={() => onScroll(s.id)}
                />
              ))}
            </List>
          ) : (
            <Text color="secondary">No sentence crossed the bias threshold.</Text>
          )}
        </VStack>
      </Section>

      {aiOnly.length > 0 && (
        <Section dividers={disagreements.length ? ["bottom"] : undefined}>
          <VStack gap={3}>
            <VStack gap={1}>
              <Heading level={3}>Bias the model missed</Heading>
              <Text type="supporting" color="secondary">
                The AI found framing in these sentences that the bias model scored as neutral.
              </Text>
            </VStack>
            <List hasDividers>
              {aiOnly.map((id) => (
                <ListItem
                  key={id}
                  align="first-line"
                  label={<Text>{byId[id].text}</Text>}
                  description={<BiasTags bias={byId[id].bias} />}
                  onClick={() => onScroll(id)}
                />
              ))}
            </List>
          </VStack>
        </Section>
      )}

      {disagreements.length > 0 && (
        <Section>
          <VStack gap={3}>
            <VStack gap={1}>
              <Heading level={3}>Model and AI disagree</Heading>
              <Text type="supporting" color="secondary">
                The AI used these as sources for claims, but the bias model flags them as loaded.
              </Text>
            </VStack>
            <List hasDividers>
              {disagreements.map((id) => (
                <ListItem key={id} align="first-line" label={<Text>{byId[id].text}</Text>} onClick={() => onScroll(id)} />
              ))}
            </List>
          </VStack>
        </Section>
      )}

      <Section padding={3}>
        <Text type="supporting" color="secondary">
          {`${OPINION_LABEL.factual}/${OPINION_LABEL.opinionated} labels: ${result.engine === "jev" ? "Jev (TypeSafe)" : "newsChecker models"} · ${result.seconds}s`}
        </Text>
      </Section>
    </VStack>
  );
}

// The AI's bias types for a sentence, each with the words it rests on.
function BiasTags({ bias }) {
  return (
    <VStack gap={1}>
      {bias.map((b, i) => (
        <HStack key={i} gap={2} vAlign="center" wrap="wrap">
          <Badge variant="orange" label={b.label} />
          <Text type="supporting" color="secondary">{`“${b.quote}”`}</Text>
        </HStack>
      ))}
    </VStack>
  );
}

// The sentence with each loaded word emphasised; hovering one shows its neutral replacement.
function LoadedSentence({ sentence }) {
  const parts = [];
  let at = 0;
  for (const w of [...sentence.loaded].sort((a, b) => a.start - b.start)) {
    if (w.start < at) continue;
    parts.push(sentence.text.slice(at, w.start));
    const word = (
      <Text key={w.start} weight="semibold" color={w.quoted ? "secondary" : "accent"}>
        {sentence.text.slice(w.start, w.end)}
      </Text>
    );
    const tip = w.quoted ? "Quoted: the speaker's words, not the outlet's" : w.neutral && `Neutral: ${w.neutral}`;
    parts.push(tip ? <Tooltip key={w.start} content={tip}>{word}</Tooltip> : word);
    at = w.end;
  }
  parts.push(sentence.text.slice(at));
  return <Text>{parts}</Text>;
}
