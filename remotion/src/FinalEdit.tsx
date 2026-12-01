import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { z } from "zod";

const isImage = (p: string) => /\.(png|jpe?g|webp)$/i.test(p);

// Per-scene Ken Burns + drift, animated natively by Remotion over a still.
// Direction alternates by index so consecutive scenes don't move identically.
const AnimatedStill: React.FC<{ src: string; index: number; durationInFrames: number }> = ({
  src,
  index,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const p = durationInFrames > 1 ? frame / (durationInFrames - 1) : 0; // 0..1
  const zoomIn = index % 2 === 0;
  const scale = zoomIn
    ? interpolate(p, [0, 1], [1.04, 1.13])
    : interpolate(p, [0, 1], [1.13, 1.04]);
  const dirs = [
    [1, 1],
    [-1, 1],
    [1, -1],
    [-1, -1],
  ];
  const [dx, dy] = dirs[index % dirs.length];
  const driftX = dx * interpolate(p, [0, 1], [0, 2.4]); // percent of frame
  const driftY = dy * interpolate(p, [0, 1], [0, 1.8]);
  return (
    <Img
      src={staticFile(src)}
      style={{
        width: "100%",
        height: "100%",
        objectFit: "cover",
        transform: `scale(${scale}) translate(${driftX}%, ${driftY}%)`,
      }}
    />
  );
};

// Contract with videoforge.render.RemotionRenderer: captions is the inlined
// video/captions.json object; clips/music are file:// URIs.
const word = z.object({ word: z.string(), start: z.number(), end: z.number() });
const scene = z.object({
  scene_id: z.string(),
  scene_number: z.number(),
  caption: z.string(),
  start: z.number(),
  end: z.number(),
  words: z.array(word),
});
const voiceClip = z.object({ src: z.string(), start: z.number() });
export const finalEditSchema = z.object({
  fps: z.number().default(30),
  width: z.number().default(1080),
  height: z.number().default(1920),
  music: z.string().default(""),
  voice: z.array(voiceClip).default([]),
  clips: z.array(z.string()).default([]),
  captions: z.object({
    total_seconds: z.number(),
    scenes: z.array(scene),
  }),
});

export const defaultProps = {
  fps: 30,
  width: 1080,
  height: 1920,
  music: "",
  voice: [] as z.infer<typeof voiceClip>[],
  clips: [] as string[],
  captions: { total_seconds: 1, scenes: [] as z.infer<typeof scene>[] },
};

type Props = z.infer<typeof finalEditSchema>;

// Caption styling follows the visual bible: "loose handwritten words in
// tea-brown ink, drawn directly into the frame ... never boxed, never typeset."
// So: ink colour (not white), a handwritten face, and a soft cream paper-halo
// for legibility over busier passages — a glow, never a box.
const INK = "#5B463A"; // tea-brown ink — the bible's caption colour
const PAPER_HALO =
  "0 0 6px #f7f3ea, 0 0 14px #f7f3ea, 0 0 26px rgba(247,243,234,0.95), 0 1px 2px rgba(247,243,234,0.9)";

const WordCaption: React.FC<{ s: z.infer<typeof scene> }> = ({ s }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = s.start + frame / fps; // absolute seconds within the timeline
  if (!s.words.length) return null; // silent/caption-less beats stay bare paper
  return (
    <AbsoluteFill
      style={{
        justifyContent: "flex-end",
        alignItems: "center",
        // Stay inside the 9:16 safe area: inset the sides, and lift off the
        // bottom ~13% that platform UI (Reels/TikTok/Shorts) and players cover.
        padding: "0 10% 13%",
      }}
    >
      {/* Flex-wrap box: every word is its own flex item, so lines wrap at word
          boundaries regardless of whitespace between spans — never one long
          overflowing line, and never a mid-word split. */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          alignItems: "baseline",
          rowGap: 2,
          columnGap: 16,
          maxWidth: "80%",
          fontFamily:
            '"Bradley Hand", "Noteworthy", "Marker Felt", "Segoe Print", cursive',
          fontSize: 56,
          lineHeight: 1.3,
          textAlign: "center",
          color: INK,
          textShadow: PAPER_HALO,
        }}
      >
        {s.words.map((w, i) => {
          const on = t >= w.start;
          const op = interpolate(t, [w.start - 0.12, w.start], [0.3, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          });
          return (
            <span key={i} style={{ opacity: on ? op : 0.3 }}>
              {w.word}
            </span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// Soft dissolve through the paper background at each scene's edges.
const SceneFade: React.FC<{ durationInFrames: number; children: React.ReactNode }> = ({
  durationInFrames,
  children,
}) => {
  const frame = useCurrentFrame();
  const f = Math.min(10, Math.floor(durationInFrames / 3));
  const opacity = interpolate(
    frame,
    [0, f, durationInFrames - f, durationInFrames],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  return <AbsoluteFill style={{ opacity }}>{children}</AbsoluteFill>;
};

const PAPER = "#f7f3ea"; // warm paper so dissolves read as page turns, not black dips

export const FinalEdit: React.FC<Props> = ({ clips, music, voice, captions, fps }) => {
  return (
    <AbsoluteFill style={{ backgroundColor: PAPER }}>
      {captions.scenes.map((s, i) => {
        const from = Math.round(s.start * fps);
        const dur = Math.max(1, Math.round((s.end - s.start) * fps));
        return (
          <Sequence key={s.scene_id} from={from} durationInFrames={dur}>
            <SceneFade durationInFrames={dur}>
              {clips[i] ? (
                isImage(clips[i]) ? (
                  <AnimatedStill src={clips[i]} index={i} durationInFrames={dur} />
                ) : (
                  <OffthreadVideo src={staticFile(clips[i])} />
                )
              ) : (
                <AbsoluteFill style={{ backgroundColor: PAPER }} />
              )}
            </SceneFade>
            <WordCaption s={s} />
          </Sequence>
        );
      })}
      {voice.map((v, i) => (
        <Sequence key={`voice-${i}`} from={Math.round(v.start * fps)}>
          <Audio src={staticFile(v.src)} />
        </Sequence>
      ))}
      {music ? <Audio src={staticFile(music)} volume={0.3} /> : null}
    </AbsoluteFill>
  );
};
