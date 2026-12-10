from django import forms

from .models import ShippingAddress


class ShippingAddressForm(forms.ModelForm):
    
    country = forms.CharField(max_length=100)
    city = forms.CharField(max_length=100)
    apartment_address = forms.CharField(max_length=100, required=False)

    def clean(self):
        data = super().clean()
        for field, placeholder in (
            ("full_name", "Noname"), ("email", "email@example.com"),
            ("street_address", "fill address"), ("apartment_address", "fill address"),
        ):
            if data.get(field) == placeholder:
                self.add_error(field, "Please enter your shipping details.")
        return data

    class Meta:
        model = ShippingAddress
        fields = ('full_name', 'email', 'street_address', 'apartment_address', 'country', 'city', 'zip_code')
        exclude = ('user',)
