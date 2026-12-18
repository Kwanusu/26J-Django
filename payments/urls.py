from django.urls import path

from . import api, views

urlpatterns = [
    path('payments/pay/', views.pay, name='payment_pay'),
    path('payments/<int:pk>/', views.status_page, name='payment_status'),
    path('payments/<int:pk>/status/', views.status_api, name='payment_status_api'),
    # JSON API (documented in Swagger UI / ReDoc)
    path('api/payments/stk-push/', api.StkPushView.as_view(), name='api_payment_create'),
    path('api/payments/<int:pk>/', api.PaymentDetailView.as_view(), name='api_payment_detail'),
    # Public URL Safaricom calls. Must match MPESA_CALLBACK_URL in .env.
    path('api/payments/callback/', api.MpesaCallbackView.as_view(), name='mpesa_callback'),
]
