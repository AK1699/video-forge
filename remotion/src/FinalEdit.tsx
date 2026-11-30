import React from "react";
import {
  AbsoluteFill,
  Audio,
  OffthreadVideo,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { z } from "zod";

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

const WordCaption: React.FC<{ s: z.infer<typeof scene> }> = ({ s }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = s.start + frame / fps; // absolute seconds within the timeline
  return (
    <AbsoluteFill
      style={{
        justifyContent: "flex-end",
        alignItems: "center",
        padding: "0 8% 12%",
      }}
    >
      <div
        style={{
          fontFamily: "Helvetica, Arial, sans-serif",
          fontSize: 54,
          lineHeight: 1.25,
          textAlign: "center",
          color: "white",
          textShadow: "0 2px 12px rgba(0,0,0,0.85)",
        }}
      >
        {s.words.map((w, i) => {
          const on = t >= w.start;
          const op = interpolate(t, [w.start - 0.12, w.start], [0.25, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          });
          return (
            <span key={i} style={{ opacity: on ? op : 0.25, marginRight: 14 }}>
              {w.word}
            </span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

export const FinalEdit: React.FC<Props> = ({ clips, music, voice, captions, fps }) => {
  return (
    <AbsoluteFill style={{ backgroundColor: "black" }}>
      {captions.scenes.map((s, i) => {
        const from = Math.round(s.start * fps);
        const dur = Math.max(1, Math.round((s.end - s.start) * fps));
        return (
          <Sequence key={s.scene_id} from={from} durationInFrames={dur}>
            {clips[i] ? (
              <OffthreadVideo src={staticFile(clips[i])} />
            ) : (
              <AbsoluteFill style={{ backgroundColor: "black" }} />
            )}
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
