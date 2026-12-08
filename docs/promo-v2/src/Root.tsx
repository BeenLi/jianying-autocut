import { Composition, Folder } from "remotion";
import { FPS, TOTAL_SEC } from "./data";
import { MAP_DEMO_FRAMES, MapDemo } from "./map/MapDemo";
import { Promo } from "./Promo";

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="Promo" component={Promo} durationInFrames={TOTAL_SEC * FPS} fps={FPS} width={1920} height={1080} />
    <Folder name="Previews">
      <Composition id="MapDemo" component={MapDemo} durationInFrames={MAP_DEMO_FRAMES} fps={FPS} width={1920} height={1080} />
    </Folder>
  </>
);
