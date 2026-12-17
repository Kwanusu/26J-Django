from django import forms

from .mpesa import normalize_phone


class PaymentForm(forms.Form):
    phone = forms.CharField(label='M-Pesa phone number', max_length=20)
    amount = forms.IntegerField(label='Amount (KES)', min_value=1, max_value=150000)

    def clean_phone(self):
        try:
            return normalize_phone(self.cleaned_data['phone'])
        except ValueError as exc:
            raise forms.ValidationError(str(exc))
