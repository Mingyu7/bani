from django.urls import path
from . import views

app_name = 'weather'

urlpatterns = [
    path('', views.weather_page, name='weather_page'),
    path('api/', views.weather_api, name='weather_api'),
]