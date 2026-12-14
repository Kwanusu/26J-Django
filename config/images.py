"""Shared helpers for image uploads stored on Cloudinary."""
from django import forms
from django.conf import settings
from django.core.files.uploadedfile import UploadedFile

MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


def uploads_enabled():
    return bool(settings.CLOUDINARY_URL)


def image_form_field(label):
    return forms.FileField(
        label=label,
        required=False,
        widget=forms.FileInput(attrs={"accept": ",".join(sorted(ALLOWED_IMAGE_TYPES))}),
        help_text="JPG, PNG, WebP or GIF, up to 5 MB.",
    )


class ImageUploadFormMixin:
    """ModelForm mixin for CloudinaryField columns listed in `image_fields`.

    * validates type and size of a new upload,
    * keeps the existing image when nothing is uploaded (a bare FileField
      would otherwise clear it),
    * adds a `remove_<field>` checkbox when an image exists.
    Put it before forms.ModelForm in the bases and use `enctype=multipart/form-data`.
    """

    image_fields = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in self.image_fields:
            if getattr(self.instance, name, None):
                self.fields[f"remove_{name}"] = forms.BooleanField(
                    required=False, label=f"Remove current {self.fields[name].label.lower()}"
                )

    def clean(self):
        cleaned = super().clean()
        for name in self.image_fields:
            upload = cleaned.get(name)
            # With no new file, FileField hands back the initial (existing) value.
            if isinstance(upload, UploadedFile):
                if upload.content_type not in ALLOWED_IMAGE_TYPES:
                    self.add_error(name, "Upload a JPG, PNG, WebP or GIF image.")
                elif upload.size > MAX_IMAGE_BYTES:
                    self.add_error(name, "The image is larger than 5 MB.")
                elif not uploads_enabled():
                    self.add_error(name, "Image uploads are not configured (set CLOUDINARY_URL).")
            elif cleaned.get(f"remove_{name}"):
                cleaned[name] = None
            else:
                cleaned[name] = getattr(self.instance, name)
        return cleaned
