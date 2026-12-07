import { Composition } from "remotion";
import { FPS, TOTAL_SEC } from "./data";
import { Promo } from "./Promo";

export const RemotionRoot: React.FC = () => (
  <Composition id="Promo" component={Promo} durationInFrames={TOTAL_SEC * FPS} fps={FPS} width={1920} height={1080} />
);
