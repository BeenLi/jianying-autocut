import { Sequence } from "remotion";
import { STEPS } from "./graph";
import { WorkflowMap } from "./WorkflowMap";

// 预览用：依次播每一步在图上的流经动画，最后是展望
const ORDER = Object.keys(STEPS) as (keyof typeof STEPS)[];
export const MAP_DEMO_FRAMES = ORDER.length * 75 + 150;

export const MapDemo: React.FC = () => (
  <>
    {ORDER.map((k, i) => (
      <Sequence key={k} name={k} from={i * 75} durationInFrames={75}>
        <WorkflowMap step={k} />
      </Sequence>
    ))}
    <Sequence name="展望" from={ORDER.length * 75} durationInFrames={150}>
      <FutureDemo />
    </Sequence>
  </>
);

import { interpolate, useCurrentFrame } from "remotion";
const FutureDemo: React.FC = () => {
  const f = useCurrentFrame();
  return <WorkflowMap future={interpolate(f, [15, 75], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })} />;
};
