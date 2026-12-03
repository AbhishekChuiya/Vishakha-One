from django.contrib import admin
from .models import Announcement, Resource, JobOpening, NewJoiner, Event


class PublishingAdmin(admin.ModelAdmin):
    list_display = ('title', 'is_published', 'published_at', 'display_order')
    list_editable = ('is_published',)
    list_filter = ('is_published', 'published_at')
    search_fields = ('title', 'summary')
    date_hierarchy = 'published_at'


@admin.register(Announcement)
class AnnouncementAdmin(PublishingAdmin):
    list_display = ('title', 'category', 'is_published', 'published_at', 'display_order')
    list_filter = ('category', 'is_published', 'published_at')


@admin.register(Resource)
class ResourceAdmin(PublishingAdmin):
    list_display = ('title', 'kind', 'department', 'is_published', 'published_at', 'display_order')
    list_filter = ('kind', 'department', 'is_published', 'published_at')


@admin.register(JobOpening)
class JobOpeningAdmin(PublishingAdmin):
    list_display = ('title', 'department', 'location', 'deadline', 'is_published')


@admin.register(NewJoiner)
class NewJoinerAdmin(PublishingAdmin):
    list_display = ('employee_name', 'designation', 'department', 'joining_date', 'is_published')
    search_fields = ('employee_name', 'designation', 'department')


@admin.register(Event)
class EventAdmin(PublishingAdmin):
    list_display = ('title', 'starts_at', 'location', 'is_published')


from .models import Activity, ActivityQuestion, ActivityOption, ActivityResponse, ActivityAnswer, ActivityParticipation, EventRSVP, DailyThought, ResourceBookmark


class ActivityOptionInline(admin.TabularInline):
    model = ActivityOption
    extra = 0


@admin.register(ActivityQuestion)
class ActivityQuestionAdmin(admin.ModelAdmin):
    list_display = ('text', 'activity', 'qtype', 'order')
    inlines = [ActivityOptionInline]


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ('title', 'kind', 'approval_status', 'is_published', 'closes_at', 'is_archived')
    list_filter = ('kind', 'approval_status', 'is_archived')
    search_fields = ('title',)


@admin.register(EventRSVP)
class EventRSVPAdmin(admin.ModelAdmin):
    list_display = ('event', 'occurrence', 'user', 'status')
    list_filter = ('status',)


@admin.register(DailyThought)
class DailyThoughtAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'show_on', 'approval_status', 'is_published')


admin.site.register(ActivityResponse)
admin.site.register(ActivityAnswer)
admin.site.register(ActivityParticipation)
admin.site.register(ResourceBookmark)


from .models import Birthday, BirthdayLike


@admin.register(Birthday)
class BirthdayAdmin(admin.ModelAdmin):
    list_display = ('person_name', 'employee_id', 'department', 'day', 'month', 'is_active')
    search_fields = ('person_name', 'employee_id', 'department')
    list_filter = ('month', 'is_active')


admin.site.register(BirthdayLike)
