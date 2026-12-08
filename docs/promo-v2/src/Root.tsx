import { Composition, Folder } from "remotion";
import { MAP_DEMO_FRAMES, MapDemo } from "./map/MapDemo";
import { Promo } from "./Promo";
import { FPS, TOTAL } from "./timeline";

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="Promo" component={Promo} durationInFrames={TOTAL} fps={FPS} width={1920} height={1080} />
    <Folder name="Previews">
      <Composition id="MapDemo" component={MapDemo} durationInFrames={MAP_DEMO_FRAMES} fps={FPS} width={1920} height={1080} />
    </Folder>
  </>
);
