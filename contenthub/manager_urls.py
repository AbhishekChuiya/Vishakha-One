from django.urls import path
from django.contrib.auth.views import LogoutView
from django.views.decorators.cache import never_cache
from . import manager_views as views
from . import announcement_overview
from . import bulk
from . import insights
from . import bulk_upload_views
from . import feedback_admin
from . import canteen_views
from . import app_logos
from . import site_settings
from . import event_participants
from . import activity_results
from . import birthday_admin
from . import archive_admin
from . import admin_tools

app_name = 'content_manager'


def cm_login_moved(request):
    """Old bookmarks of the Content Manager sign-in page go to the employee sign-in, then straight back into Content Manager."""
    from django.shortcuts import redirect
    from django.urls import reverse
    from django.utils.http import url_has_allowed_host_and_scheme, urlencode
    nxt = request.GET.get('next') or '/content-manager/'
    if not (url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()) and nxt.startswith('/content-manager/')):
        nxt = '/content-manager/'
    return redirect(f"{reverse('accounts:login')}?{urlencode({'next': nxt})}")

urlpatterns = [
    # Content Manager has no sign-in page of its own: people sign in on the employee portal and open Content Manager from there.
    path("login/", cm_login_moved, name="login"),
    path('logout/', never_cache(LogoutView.as_view(next_page='accounts:login')), name='logout'),
    path('canteen-menu/', canteen_views.edit_week, name='canteen_menu'),
    path('canteen-menu/sample/', canteen_views.sample_file, name='canteen_sample'),
    path('canteen-menu/upload/', canteen_views.upload_week, name='canteen_upload'),
    path('app-logos/', app_logos.app_logos, name='app_logos'),
    path('archive/', archive_admin.archive, name='archive_page'),
    path('archive/bulk/', bulk.archive_bulk, name='archive_bulk'),
    path('reports/', admin_tools.usage_report, name='usage_report'),
    path('acknowledgements/', insights.acknowledgements, name='acknowledgements'),
    path('acknowledgements/<int:pk>/', insights.acknowledgement_detail, name='acknowledgement_detail'),
    path('content-insights/', insights.content_insights, name='content_insights'),
    path('content-insights/<str:ref>/', insights.content_insights_who, name='content_insights_who'),
    path('feedback/', feedback_admin.feedback_list, name='feedback'),
    path('feedback/<int:pk>/screenshot/', feedback_admin.feedback_image, name='feedback_image'),
    path('feedback/<int:pk>/update/', feedback_admin.feedback_update, name='feedback_update'),
    path('online/', admin_tools.online_now, name='online_now'),
    path('team-access/', admin_tools.team_access, name='team_access'),
    path('team-access/save/', admin_tools.team_access_save, name='team_access_save'),
    path('security/', admin_tools.security, name='security'),
    path('security/unlock/', admin_tools.security_unlock, name='security_unlock'),
    path('security/sign-out-all/', admin_tools.security_signout_all, name='security_signout_all'),
    path('security/sign-out-person/', admin_tools.signout_person, name='signout_person'),
    path('send-notification/', admin_tools.send_notification, name='send_notification'),
    path('notification-settings/', admin_tools.notification_settings, name='notification_settings'),
    path('recognition/', admin_tools.recognition_admin, name='recognition_admin'),
    path('translations/', admin_tools.translations, name='translations'),
    path('translations/run/', admin_tools.translation_run, name='translations_run'),
    path('privacy-notice/', admin_tools.privacy_admin, name='privacy_admin'),
    path('recognition/add/', admin_tools.recognition_edit, name='recognition_add'),
    path('recognition/<int:pk>/edit/', admin_tools.recognition_edit, name='recognition_edit'),
    path('recognition/<int:pk>/likes/', admin_tools.recognition_likes, name='recognition_likes'),
    path('recognition/<int:pk>/toggle/', admin_tools.recognition_toggle, name='recognition_toggle'),
    path('recognition/<int:pk>/delete/', admin_tools.recognition_delete, name='recognition_delete'),
    path('bulk-upload/', bulk_upload_views.bulk_upload, name='bulk_upload'),
    path('bulk-upload/sample/<slug:key>/', bulk_upload_views.sample, name='bulk_upload_sample'),
    path('birthdays/', birthday_admin.birthdays, name='birthdays'),
    path('birthdays/sample/', birthday_admin.sample, name='birthdays_sample'),
    path('activities/<int:pk>/results/', activity_results.results, name='activity_results'),
    path('events/<int:pk>/participants/', event_participants.participants, name='event_participants'),
    path('applications/', site_settings.applications, name='applications'),
    path('menu-order/', admin_tools.menu_order, name='menu_order'),
    path('festivals/', admin_tools.festivals, name='festivals'),
    path('appearance/', admin_tools.appearance, name='appearance'),
    path('home-sections/', admin_tools.home_sections, name='home_sections'),
    path('helpful-links/', site_settings.helpful_links, name='helpful_links'),
    path('announcement-overview/', announcement_overview.announcement_overview, name='announcement_overview'),
    path('notifications/', views.notification_center, name='notification_center'),
    path('notifications/read-all/', views.mark_all_notifications_read, name='notifications_read_all'),
    path('approval-queue/', views.approval_queue, name='approval_queue'),
    path('approval-analytics/', views.approval_analytics, name='approval_analytics'),
    path('approval-analytics/export/', views.approval_analytics_export, name='approval_analytics_export'),
    path('approval-queue/export/', views.approval_queue_export, name='approval_queue_export'),
    path('', views.dashboard, name='dashboard'),
    path('notifications/<int:pk>/dismiss/', views.dismiss_notification, name='notification_dismiss'),
    path('notifications/<int:pk>/open/', views.mark_notification_read, name='notification_open'),
    path('notifications/<int:pk>/go/', views.notification_go, name='notification_go'),
    path('<slug:slug>/', views.listing, name='list'),
    path('<slug:slug>/bulk/', bulk.bulk, name='bulk'),
    path('<slug:slug>/new/', views.edit, name='new'),
    path('<slug:slug>/<int:pk>/history/', views.approval_history, name='approval_history'),
    path('<slug:slug>/<int:pk>/edit/', views.edit, name='edit'),
    path('<slug:slug>/<int:pk>/delete/', views.delete, name='delete'),
    path('<slug:slug>/<int:pk>/review/', views.review, name='review'),
    path('<slug:slug>/<int:pk>/publish/', views.toggle_publish, name='publish'),
    path('<slug:slug>/<int:pk>/archive/', views.archive, name='archive'),
]
