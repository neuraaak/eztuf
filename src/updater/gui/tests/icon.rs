use std::fs;

use eztuf_updater_gui::icon;
use image::{ImageFormat, Rgba, RgbaImage};
use tempfile::tempdir;

#[test]
fn png_and_ico_files_are_recognized_by_content() {
    let root = tempdir().unwrap();
    for format in [ImageFormat::Png, ImageFormat::Ico] {
        let path = root.path().join("icon.bin");
        RgbaImage::from_pixel(64, 64, Rgba([10, 200, 30, 255]))
            .save_with_format(&path, format)
            .unwrap();
        let icon = icon::load(&path).unwrap();
        assert_eq!(icon.size(), [64, 64]);
        let window = icon.window();
        assert_eq!((window.width, window.height), (64, 64));
        assert_eq!(window.rgba[..4], [10, 200, 30, 255]);
    }
}

#[test]
fn large_icons_are_reduced_and_keep_their_proportions() {
    let root = tempdir().unwrap();
    let path = root.path().join("wide.png");
    RgbaImage::new(1024, 512).save(&path).unwrap();
    assert_eq!(icon::load(&path).unwrap().size(), [256, 128]);
}

#[test]
fn unusable_icons_are_ignored_instead_of_blocking_the_update() {
    let root = tempdir().unwrap();
    assert!(icon::load(&root.path().join("missing.png")).is_none());
    let path = root.path().join("broken.png");
    fs::write(&path, "not an image").unwrap();
    assert!(icon::load(&path).is_none());
}
