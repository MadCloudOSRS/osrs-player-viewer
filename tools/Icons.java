import java.awt.Graphics;
import java.awt.image.BufferedImage;
import java.io.File;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import javax.imageio.ImageIO;
import net.runelite.cache.definitions.TextureDefinition;
import net.runelite.cache.definitions.loaders.ItemLoader;
import net.runelite.cache.definitions.loaders.ModelLoader;
import net.runelite.cache.definitions.loaders.SpriteLoader;
import net.runelite.cache.definitions.loaders.TextureLoader;
import net.runelite.cache.item.ItemSpriteFactory;

/**
 * Draws sheets with the inventory icons of items, with RuneLite's copy of the client's own drawing code.
 * Arguments: a folder and the number of icons in a row. The folder has files from the game cache as "item-4151",
 * "model-..", "texture-.." and "sprite-..", and for each sheet a file "ids-.." with an item id on every line. The
 * result is written next to it as "sheet-...png". pictures.py prepares all of this.
 */
class Icons {
    static final int WIDTH = 36, HEIGHT = 32, SHADOW = 0x302020;

    public static void main(String[] args) throws IOException {
        Path folder = Path.of(args[0]);
        int columns = Integer.parseInt(args[1]);
        TextureDefinition[] textures = textures(folder);
        for (File list : files(folder, "ids-")) {
            int[] ids = Files.readAllLines(list.toPath()).stream().mapToInt(Integer::parseInt).toArray();
            String name = list.getName().replace("ids-", "sheet-") + ".png";
            ImageIO.write(sheet(folder, textures, ids, columns), "png", folder.resolve(name).toFile());
        }
    }

    static BufferedImage sheet(Path folder, TextureDefinition[] textures, int[] ids, int columns) throws IOException {
        BufferedImage sheet = new BufferedImage(columns * WIDTH, (ids.length + columns - 1) / columns * HEIGHT,
            BufferedImage.TYPE_INT_ARGB);
        Graphics graphics = sheet.getGraphics();
        for (int i = 0; i < ids.length; i++) {
            BufferedImage icon = ItemSpriteFactory.createSprite(
                id -> new ItemLoader().load(id, read(folder, "item", id)),
                id -> new ModelLoader().load(id, read(folder, "model", id)),
                (id, frame) -> new SpriteLoader().load(id, read(folder, "sprite", id))[frame],
                () -> textures, ids[i], 1, 1, SHADOW, false);
            int[] shift = toCentre(icon);
            graphics.drawImage(icon, i % columns * WIDTH + shift[0], i / columns * HEIGHT + shift[1], null);
        }
        return sheet;
    }

    /** How far to move an icon to centre what is visible: the game leaves uneven space around it. */
    static int[] toCentre(BufferedImage icon) {
        int left = WIDTH, right = -1, top = HEIGHT, bottom = -1;
        for (int y = 0; y < HEIGHT; y++) {
            for (int x = 0; x < WIDTH; x++) {
                if (icon.getRGB(x, y) >>> 24 != 0) {
                    left = Math.min(left, x);
                    right = Math.max(right, x);
                    top = Math.min(top, y);
                    bottom = Math.max(bottom, y);
                }
            }
        }
        return right < 0 ? new int[2] : new int[] {(WIDTH - 1 - left - right) / 2, (HEIGHT - 1 - top - bottom) / 2};
    }

    static TextureDefinition[] textures(Path folder) {
        File[] files = files(folder, "texture-");
        TextureDefinition[] textures = new TextureDefinition[files.length];
        for (int i = 0; i < files.length; i++) {
            int id = Integer.parseInt(files[i].getName().substring("texture-".length()));
            textures[i] = new TextureLoader().setRev233(true).load(id, read(folder, "texture", id));
        }
        return textures;
    }

    static File[] files(Path folder, String prefix) {
        return folder.toFile().listFiles((dir, name) -> name.startsWith(prefix));
    }

    static byte[] read(Path folder, String kind, int id) {
        try {
            return Files.readAllBytes(folder.resolve(kind + "-" + id));
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }
}
