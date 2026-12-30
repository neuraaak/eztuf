//! Application icon shown in place of the letter badge and on the window.
use std::io;
use std::path::Path;

use eframe::egui::{
    Color32, ColorImage, Context, IconData, TextureFilter, TextureHandle, TextureOptions,
};
use image::{ImageError, ImageReader, imageops::FilterType};

/// Enough for a 40-point badge on any display and for window icons.
const MAX_SIDE: u32 = 256;

pub struct AppIcon(ColorImage);

/// Decorative: an unreadable icon is reported and the letter badge stays.
pub fn load(path: &Path) -> Option<AppIcon> {
    match read(path) {
        Ok(icon) => Some(icon),
        Err(error) => {
            eprintln!(
                "eztuf-updater-gui: icon ignored, {}: {error}",
                path.display()
            );
            None
        }
    }
}

/// Reads a PNG or ICO file, recognized by its content.
pub fn read(path: &Path) -> Result<AppIcon, ImageError> {
    let mut reader = ImageReader::open(path)?.with_guessed_format()?;
    let mut limits = image::Limits::default();
    limits.max_image_width = Some(4096);
    limits.max_image_height = Some(4096);
    reader.limits(limits);
    let mut pixels = reader.decode()?.into_rgba8();
    // Premultiplied, so that transparent pixels do not bleed when resized.
    for pixel in pixels.pixels_mut() {
        let [r, g, b, a] = pixel.0;
        pixel.0 = Color32::from_rgba_unmultiplied(r, g, b, a).to_array();
    }
    let side = pixels.width().max(pixels.height());
    if side == 0 {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "empty image").into());
    }
    if side > MAX_SIDE {
        let scaled = |length: u32| (length * MAX_SIDE / side).max(1);
        let (width, height) = (scaled(pixels.width()), scaled(pixels.height()));
        pixels = image::imageops::resize(&pixels, width, height, FilterType::Triangle);
    }
    let size = [pixels.width() as usize, pixels.height() as usize];
    Ok(AppIcon(ColorImage::from_rgba_premultiplied(size, &pixels)))
}

impl AppIcon {
    pub fn size(&self) -> [usize; 2] {
        self.0.size
    }

    pub fn texture(&self, ctx: &Context) -> TextureHandle {
        let options = TextureOptions::LINEAR.with_mipmap_mode(Some(TextureFilter::Linear));
        ctx.load_texture("app-icon", self.0.clone(), options)
    }

    pub fn window(&self) -> IconData {
        let [width, height] = self.0.size;
        IconData {
            rgba: self
                .0
                .pixels
                .iter()
                .flat_map(Color32::to_srgba_unmultiplied)
                .collect(),
            width: width as u32,
            height: height as u32,
        }
    }
}
