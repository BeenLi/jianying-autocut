import { Composition, Folder } from "remotion";
import { MAP_DEMO_FRAMES, MapDemo } from "./map/MapDemo";
import { Cover } from "./Cover";
import { Promo } from "./Promo";
import { FPS, TOTAL } from "./timeline";

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="Promo" component={Promo} durationInFrames={TOTAL} fps={FPS} width={1920} height={1080} />
    <Composition id="Cover" component={Cover} durationInFrames={1} fps={FPS} width={1440} height={1080} />
    <Folder name="Previews">
      <Composition id="MapDemo" component={MapDemo} durationInFrames={MAP_DEMO_FRAMES} fps={FPS} width={1920} height={1080} />
    </Folder>
  </>
);
