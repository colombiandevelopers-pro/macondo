// Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

import java.awt.Color;
import java.awt.Font;
import java.awt.FontMetrics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import java.io.BufferedOutputStream;
import java.io.DataOutputStream;
import java.io.File;

/** Rasterize printable ASCII from a declared TTF to a 16x16-cell GPU atlas. */
public class Ps1FontRaster {
    public static void main(String[] args) throws Exception {
        if (args.length != 1) throw new IllegalArgumentException("expected a TTF path");
        Font font = Font.createFont(Font.TRUETYPE_FONT, new File(args[0])).deriveFont(10.0f);
        BufferedImage image = new BufferedImage(256, 96, BufferedImage.TYPE_INT_ARGB);
        Graphics2D g = image.createGraphics();
        g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_OFF);
        g.setFont(font);
        g.setColor(Color.WHITE);
        FontMetrics metrics = g.getFontMetrics();
        DataOutputStream out = new DataOutputStream(new BufferedOutputStream(System.out));
        for (int c = 32; c <= 126; c++) {
            int i = c - 32;
            int width = Math.max(1, Math.min(16, metrics.charWidth((char)c)));
            out.writeByte(width);
            g.drawString(String.valueOf((char)c), (i % 16) * 16, (i / 16) * 16 + metrics.getAscent());
        }
        g.dispose();
        for (int y = 0; y < image.getHeight(); y++)
            for (int x = 0; x < image.getWidth(); x++)
                out.writeByte((image.getRGB(x, y) >>> 24) == 0 ? 0 : 1);
        out.flush();
    }
}
