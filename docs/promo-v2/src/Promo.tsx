import { Sequence, Track } from "remotion";
import { FPS, SCENES } from "./data";
import { Placeholder } from "./scenes/Placeholder";

let at = 0;
const TIMED = SCENES.map((s) => {
  const from = at;
  at += s.sec * FPS;
  return { ...s, from, dur: s.sec * FPS };
});

export const Promo: React.FC = () => (
  <Track name="Scenes">
    {TIMED.map((s) => (
      <Sequence key={s.id} name={s.stage} from={s.from} durationInFrames={s.dur}>
        <Placeholder stage={s.stage} lines={s.lines} />
      </Sequence>
    ))}
  </Track>
);
