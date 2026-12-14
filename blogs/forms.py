from django import forms
from config.images import ImageUploadFormMixin, image_form_field
from accounts.models import Role
from accounts.permissions import get_role

from .models import Article, Author, Comment


class BlogForm(ImageUploadFormMixin, forms.ModelForm):
    author = forms.ModelChoiceField(
        queryset=Author.objects.all(),
        empty_label="Select an Author",
    )

    image = image_form_field("Cover image")
    image_fields = ("image",)

    class Meta:
        model = Article
        fields = ["author", "title", "body", "image", "is_published"]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 6}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Authors can only write as themselves, so they do not get the picker.
        self.restrict_to_user = bool(user) and get_role(user) == Role.AUTHOR and not user.is_superuser
        if self.restrict_to_user:
            del self.fields["author"]

        input_classes = (
            "w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 "
            "text-sm text-slate-900 shadow-sm focus:border-blue-600 "
            "focus:outline-none focus:ring-2 focus:ring-blue-500/30"
        )
        checkbox_classes = (
            "h-4 w-4 rounded border-slate-300 text-blue-600 "
            "focus:ring-2 focus:ring-blue-500/30"
        )

        for field_name, field in self.fields.items():
            existing_classes = field.widget.attrs.get("class", "")
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = f"{checkbox_classes} {existing_classes}".strip()
            else:
                field.widget.attrs["class"] = f"{input_classes} {existing_classes}".strip()


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["body"]
        labels = {"body": "Add a comment"}
        widgets = {
            "body": forms.Textarea(attrs={
                "rows": 3,
                "maxlength": Comment.MAX_LENGTH,
                "placeholder": "Share your thoughts...",
                "class": "w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm shadow-sm "
                         "focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-500/30",
            }),
        }

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("Write something before posting.")
        if len(body) > Comment.MAX_LENGTH:
            raise forms.ValidationError(f"Comments are limited to {Comment.MAX_LENGTH} characters.")
        return body
