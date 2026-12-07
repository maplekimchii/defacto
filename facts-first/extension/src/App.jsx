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

  // First open: analyze the current page. Switching tabs or navigating resets to idle.
  useEffect(() => {
    // Opened from "Analyze selection": the panel may mount after the selection was stored.
    chrome.storage.session.get("selection").then(({ selection }) => {
      if (selection && Date.now() - selection.at < 5000) {
        chrome.storage.session.remove("selection");
        run({ title: "", text: selection.text }, "local");
      } else run(null, "local");
    });
    const reset = () => {
      seq.current++;
      setResult(null);
      setPhase("idle");
    };
    const onUpdated = (tabId, info) => tabId === tabRef.current && info.status === "complete" && reset();
    chrome.tabs.onActivated.addListener(reset);
    chrome.tabs.onUpdated.addListener(onUpdated);
    return () => {
      chrome.tabs.onActivated.removeListener(reset);
      chrome.tabs.onUpdated.removeListener(onUpdated);
    };
  }, [run]);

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
  }, [phase, result, factsFirst, neutralWording]);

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
                disabledMessage="Needs an Anthropic key on the server (ANTHROPIC_API_KEY)."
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
  const byId = Object.fromEntries(sentences.map((s) => [s.id, s]));
  const loaded = sentences
    .filter((s) => s.loaded.length)
    .sort((a, b) => b.biased_prob - a.biased_prob);
  const opinionCount = sentences.filter((s) => s.opinion !== "factual").length;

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
              description={hasLlm ? undefined : "Set ANTHROPIC_API_KEY where the server runs. The classifier results below work without it."}
            />
          )}
        </VStack>
      </Section>

      <Section dividers={["bottom"]}>
        <VStack gap={3}>
          <Heading level={3}>How it's written</Heading>
          <HStack gap={2} vAlign="end">
            <Text type="display-2" hasTabularNumbers>{String(opinionCount)}</Text>
            <Text color="secondary">{`of ${sentences.length} sentences carry opinion or framing`}</Text>
          </HStack>
          <OpinionBar sentences={sentences} onSelect={(s) => onScroll(s.id)} />
          {result.truncated && (
            <Text type="supporting" color="secondary">Long article: only the first 150 sentences were analyzed.</Text>
          )}
        </VStack>
      </Section>

      <Section dividers={disagreements.length ? ["bottom"] : undefined}>
        <VStack gap={3}>
          <VStack gap={1}>
            <Heading level={3}>Loaded sentences</Heading>
            <Text type="supporting" color="secondary">Highlighted words pushed the bias model's score up the most.</Text>
          </VStack>
          {loaded.length ? (
            <List hasDividers>
              {loaded.map((s) => (
                <ListItem
                  key={s.id}
                  align="first-line"
                  label={<LoadedSentence sentence={s} />}
                  endContent={<Text type="label" color="secondary" hasTabularNumbers>{`${Math.round(s.biased_prob * 100)}%`}</Text>}
                  onClick={() => onScroll(s.id)}
                />
              ))}
            </List>
          ) : (
            <Text color="secondary">No sentence crossed the bias threshold.</Text>
          )}
        </VStack>
      </Section>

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

// The sentence with each loaded word emphasised; hovering one shows its neutral replacement.
function LoadedSentence({ sentence }) {
  const parts = [];
  let at = 0;
  for (const w of [...sentence.loaded].sort((a, b) => a.start - b.start)) {
    if (w.start < at) continue;
    parts.push(sentence.text.slice(at, w.start));
    const word = (
      <Text key={w.start} weight="semibold" color="accent">{sentence.text.slice(w.start, w.end)}</Text>
    );
    parts.push(w.neutral ? <Tooltip key={w.start} content={`Neutral: ${w.neutral}`}>{word}</Tooltip> : word);
    at = w.end;
  }
  parts.push(sentence.text.slice(at));
  return <Text>{parts}</Text>;
}
