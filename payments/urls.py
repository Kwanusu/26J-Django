from django.urls import path

from . import views

urlpatterns = [
    path('payments/pay/', views.pay, name='payment_pay'),
    path('payments/<int:pk>/', views.status_page, name='payment_status'),
    path('payments/<int:pk>/status/', views.status_api, name='payment_status_api'),
    # Public URL Safaricom calls. Must match MPESA_CALLBACK_URL in .env.
    path('api/payments/callback/', views.mpesa_callback, name='mpesa_callback'),
]
