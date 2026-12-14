from django import forms
from .models import Article, Author


class BlogForm(forms.ModelForm):
    author = forms.ModelChoiceField(
        queryset=Author.objects.all(),
        empty_label="Select an Author",
    )

    class Meta:
        model = Article
        fields = ["author", "title", "body", "is_published"]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 6}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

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