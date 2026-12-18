from unittest import mock

import cloudinary
from cloudinary import CloudinaryResource
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Role
from .models import Article, Author

User = get_user_model()
PASSWORD = "S3cure-pass-phrase!"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def fake_upload(file, **options):
    """Stands in for Cloudinary so no network call is made."""
    return CloudinaryResource(public_id=f"{options['folder']}/abc123", version="1700000000",
                              format="png", type="upload", resource_type="image")


def png(name="pic.png", content_type="image/png", content=PNG):
    return SimpleUploadedFile(name, content, content_type=content_type)


@override_settings(CLOUDINARY_URL="cloudinary://key:secret@demo")
class ImageUploadTests(TestCase):
    def setUp(self):
        cloudinary.config(cloud_name="demo", api_key="key", api_secret="secret", secure=True)
        patcher = mock.patch("cloudinary.uploader.upload_resource", side_effect=fake_upload)
        self.upload = patcher.start()
        self.addCleanup(patcher.stop)

        self.user = User.objects.create_user("writer", "w@example.com", PASSWORD)
        self.user.profile.role = Role.AUTHOR
        self.user.profile.save()
        self.client.force_login(self.user)

    def profile_data(self, **extra):
        return {"first_name": "W", "last_name": "R", "email": "w@example.com", "bio": "", "phone": "", **extra}

    # --- avatar -------------------------------------------------------------
    def test_avatar_upload_is_stored_and_shown(self):
        response = self.client.post(reverse("profile"), self.profile_data(avatar=png()))
        self.assertRedirects(response, reverse("profile"))
        profile = self.user.profile.__class__.objects.get(user=self.user)
        self.assertEqual(profile.avatar.public_id, "blogs/avatars/abc123")
        self.assertIn("res.cloudinary.com/demo/", profile.avatar_url)
        self.assertContains(self.client.get(reverse("profile")), profile.avatar_url)

    def test_saving_profile_without_a_file_keeps_the_avatar(self):
        self.client.post(reverse("profile"), self.profile_data(avatar=png()))
        self.client.post(reverse("profile"), self.profile_data(bio="Updated"))
        profile = self.user.profile.__class__.objects.get(user=self.user)
        self.assertEqual(profile.bio, "Updated")
        self.assertIsNotNone(profile.avatar)
        self.assertEqual(self.upload.call_count, 1)

    def test_avatar_can_be_removed(self):
        self.client.post(reverse("profile"), self.profile_data(avatar=png()))
        self.client.post(reverse("profile"), self.profile_data(remove_avatar="on"))
        profile = self.user.profile.__class__.objects.get(user=self.user)
        self.assertIsNone(profile.avatar)
        self.assertIsNone(profile.avatar_url)

    def test_rejects_non_images_and_oversize_files(self):
        bad_type = self.client.post(reverse("profile"), self.profile_data(
            avatar=png("evil.html", "text/html", b"<script>")))
        self.assertContains(bad_type, "Upload a JPG, PNG, WebP or GIF image.")
        big = self.client.post(reverse("profile"), self.profile_data(
            avatar=png(content=b"0" * (5 * 1024 * 1024 + 1))))
        self.assertContains(big, "larger than 5 MB")
        self.upload.assert_not_called()

    @override_settings(CLOUDINARY_URL="")
    def test_upload_is_refused_cleanly_when_cloudinary_is_not_configured(self):
        response = self.client.post(reverse("profile"), self.profile_data(avatar=png()))
        self.assertContains(response, "Image uploads are not configured")
        self.upload.assert_not_called()

    # --- blog cover image ---------------------------------------------------
    def test_author_can_add_cover_image_to_article(self):
        response = self.client.post(reverse("add_blog"), {
            "title": "With picture", "body": "text", "image": png(), "is_published": "on"})
        self.assertRedirects(response, reverse("dashboard"))
        article = Article.objects.get(title="With picture")
        self.assertEqual(article.image.public_id, "blogs/articles/abc123")
        self.assertIn("w_800", article.image_url)
        home = self.client.get(reverse("home"))
        self.assertContains(home, article.image_url)
        self.assertContains(self.client.get(reverse("dashboard")), article.thumb_url)

    def test_article_without_image_still_works_and_edit_keeps_image(self):
        self.client.post(reverse("add_blog"), {"title": "Plain", "body": "text", "is_published": "on"})
        article = Article.objects.get(title="Plain")
        self.assertIsNone(article.image_url)
        self.client.post(reverse("edit_blog", args=[article.pk]), {"title": "Plain", "body": "t", "image": png()})
        self.client.post(reverse("edit_blog", args=[article.pk]), {"title": "Renamed", "body": "t"})
        article.refresh_from_db()
        self.assertEqual(article.title, "Renamed")
        self.assertIsNotNone(article.image)

    def test_api_exposes_image_url(self):
        author = Author.objects.create(user=self.user, first_name="W", last_name="R", email="w@example.com")
        article = Article.objects.create(title="API", body="b", author=author, image="blogs/articles/abc123", is_published=True)
        data = self.client.get(reverse("blogs-detail", args=[article.pk])).json()
        self.assertIn("res.cloudinary.com/demo/", data["image_url"])
