from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('upload/', views.upload_pdf, name='upload_pdf'),
    path('view/<int:pk>/', views.view_text, name='view_text'),
    path('download/<int:pk>/', views.download_text, name='download_text'),
    path('download-csv/<int:pk>/', views.download_csv, name='download_csv'),
    path('download-all-csv/', views.download_all_csv, name='download_all_csv'),
]
