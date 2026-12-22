from django.urls import path
from . import views

app_name = "stock"
urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("entry/", views.entry, name="entry"),
    path("trends/", views.trends, name="trends"),
    path("charts/<str:group>.png", views.chart, name="chart"),
]
