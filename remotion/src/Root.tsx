import React from "react";
import { Composition } from "remotion";
import { FinalEdit, finalEditSchema, defaultProps } from "./FinalEdit";

// Duration/size come from the props video-forge passes (captions.total_seconds,
// width, height, fps). calculateMetadata keeps the timeline exact.
export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="FinalEdit"
      component={FinalEdit}
      schema={finalEditSchema}
      defaultProps={defaultProps}
      fps={30}
      width={1080}
      height={1920}
      calculateMetadata={({ props }) => {
        const fps = props.fps ?? 30;
        const seconds = props.captions?.total_seconds ?? 1;
        return {
          durationInFrames: Math.max(1, Math.round(seconds * fps)),
          fps,
          width: props.width ?? 1080,
          height: props.height ?? 1920,
        };
      }}
    />
  );
};
