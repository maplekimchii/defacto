import { HStack } from "@astryxdesign/core/HStack";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";

// Ordinal one-hue ramp (Astryx data tokens), validated with the dataviz skill's
// validate_palette.js --ordinal against gothic's dark surface (#101314): all checks pass.
export const OPINION_COLOR = {
  factual: "var(--color-data-blue-4)",
  somewhat: "var(--color-data-blue-3)",
  opinionated: "var(--color-data-blue-2)",
};
export const OPINION_LABEL = { factual: "Factual", somewhat: "Mixed", opinionated: "Opinion" };

const HEIGHT = 12;
const GAP = 2; // surface gap between segments (dataviz mark spec)

// One segment per sentence, in reading order, so the bar doubles as a map of the article.
export function OpinionBar({ sentences, onSelect }) {
  const n = sentences.length;
  const w = 1000;
  const seg = (w - GAP * (n - 1)) / n;
  return (
    <VStack gap={2}>
      <svg
        viewBox={`0 0 ${w} ${HEIGHT}`}
        preserveAspectRatio="none"
        width="100%"
        height={HEIGHT}
        role="img"
        aria-label={`Sentences in reading order: ${n}`}
      >
        {sentences.map((s, i) => (
          <rect
            key={s.id}
            x={i * (seg + GAP)}
            y={0}
            width={Math.max(seg, 1)}
            height={HEIGHT}
            rx={i === 0 || i === n - 1 ? HEIGHT / 2 : 0}
            fill={OPINION_COLOR[s.opinion]}
            onClick={() => onSelect(s)}
          >
            <title>{`${OPINION_LABEL[s.opinion]} · ${s.text}`}</title>
          </rect>
        ))}
      </svg>
      <HStack gap={3} wrap="wrap">
        {Object.keys(OPINION_COLOR).map((k) => (
          <HStack key={k} gap={1} vAlign="center">
            <svg width="10" height="10" aria-hidden="true">
              <rect width="10" height="10" rx="2" fill={OPINION_COLOR[k]} />
            </svg>
            <Text type="supporting" color="secondary">
              {`${OPINION_LABEL[k]} ${sentences.filter((s) => s.opinion === k).length}`}
            </Text>
          </HStack>
        ))}
      </HStack>
    </VStack>
  );
}
