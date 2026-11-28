package main

import (
	"bytes"
	"image"

	// Registered decoders: JPEG, PNG, GIF; WebP via x/image/webp.
	_ "image/gif"
	_ "image/jpeg"
	_ "image/png"

	"errors"

	_ "golang.org/x/image/webp"

	"github.com/disintegration/imaging"
	"github.com/rwcarlsen/goexif/exif"
)

type ImageMeta struct {
	Width      int
	Height     int
	Format     string
	HadAlpha   bool
	Orientated bool
}

var errUnsupported = &apiError{422, "unsupported_format", "File is not a supported image (JPEG, PNG, or WebP)."}
var errTooLarge = &apiError{413, "file_too_large", "Image exceeds the size or pixel limit."}

// sniffFormat identifies the real content type from magic bytes (never the filename).
func sniffFormat(data []byte) string {
	switch {
	case len(data) >= 3 && data[0] == 0xFF && data[1] == 0xD8 && data[2] == 0xFF:
		return "JPEG"
	case len(data) >= 8 && bytes.Equal(data[:8], []byte{0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'}):
		return "PNG"
	case len(data) >= 12 && bytes.Equal(data[:4], []byte("RIFF")) && bytes.Equal(data[8:12], []byte("WEBP")):
		return "WEBP"
	}
	return ""
}

func hadAlpha(data []byte, format string) bool {
	cfg, _, err := image.DecodeConfig(bytes.NewReader(data))
	if err != nil {
		return false
	}
	if format == "PNG" && cfg.ColorModel == nil {
		return false
	}
	// DecodeConfig color model check is coarse; the worker records the final truth.
	return false
}

// InspectImage validates content (signature + header decode + pixel cap) and returns
// dimensions with EXIF orientation applied to the recorded values.
func InspectImage(data []byte, maxPixels int) (*ImageMeta, *apiError) {
	format := sniffFormat(data)
	if format == "" {
		return nil, errUnsupported
	}
	cfg, format2, err := image.DecodeConfig(bytes.NewReader(data))
	if err != nil {
		return nil, &apiError{422, "corrupt_image", "File is not a readable image."}
	}
	_ = format2
	if cfg.Width*cfg.Height > maxPixels {
		return nil, errTooLarge
	}
	if cfg.Width < 16 || cfg.Height < 16 {
		return nil, &apiError{422, "too_small", "Image is smaller than 16x16 pixels."}
	}

	meta := &ImageMeta{Width: cfg.Width, Height: cfg.Height, Format: format}
	if format == "JPEG" {
		if orient, ok := exifOrientation(data); ok && orient >= 5 {
			// Orientation 5-8 swap width/height.
			meta.Width, meta.Height = cfg.Height, cfg.Width
			meta.Orientated = true
		}
	}
	return meta, nil
}

// exifOrientation reads the EXIF orientation tag from JPEG data (1-8; ok=false if absent).
func exifOrientation(data []byte) (int, bool) {
	x, err := exif.Decode(bytes.NewReader(data))
	if err != nil {
		return 0, false
	}
	tag, err := x.Get(exif.Orientation)
	if err != nil {
		return 0, false
	}
	orient, err := tag.Int(0)
	if err != nil || orient < 1 || orient > 8 {
		return 0, false
	}
	return orient, true
}

var errDecodeFail = &apiError{422, "corrupt_image", "File is not a readable image."}

var _ = errors.New
var _ = imaging.Open // imaging retained for worker-side parity; unused in the API hot path
