from django.contrib import admin

from .models import Event, Feedback, Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('config', 'qty', 'unit_price', 'value')
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'created_at', 'customer_name', 'city', 'total', 'status')
    list_filter = ('status', 'created_at')
    search_fields = ('id', 'customer_name', 'email', 'city')
    list_editable = ('status',)
    readonly_fields = ('id', 'created_at', 'gross', 'discount', 'total', 'net', 'vat', 'session_id',
                       'payment_method', 'paid_at')
    inlines = [OrderItemInline]
    date_hierarchy = 'created_at'


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('type', 'session_id', 'created_at')
    list_filter = ('type', 'created_at')
    search_fields = ('session_id',)


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ('rating', 'order', 'created_at', 'comment')
    list_filter = ('rating',)
