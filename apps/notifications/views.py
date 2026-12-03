from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.conf import settings
from .models import Notification, SentEmail

@login_required
def notification_list(request):
    sort_order = request.GET.get('sort', 'asc')
    if sort_order == 'desc':
        notifications = Notification.objects.filter(user=request.user).order_by('-created_at')
    else:
        notifications = Notification.objects.filter(user=request.user).order_by('created_at')
    return render(request, 'notifications/notification_list.html', {
        'notifications': notifications,
        'sort_order': sort_order,
    })

@login_required
def notification_detail(request, pk):
    notification = get_object_or_404(Notification, pk=pk, user=request.user)
    notification.is_read = True
    notification.save()
    return render(request, 'notifications/notification_detail.html', {'notification': notification})

@login_required
def unread_notifications(request):
    sort_order = request.GET.get('sort', 'asc')
    if sort_order == 'desc':
        notifications = Notification.objects.filter(user=request.user, is_read=False).order_by('-created_at')
    else:
        notifications = Notification.objects.filter(user=request.user, is_read=False).order_by('created_at')
    return render(request, 'notifications/unread_notifications.html', {
        'notifications': notifications,
        'sort_order': sort_order,
    })

@login_required
def email_templates(request):
    # Dummy placeholder view
    return render(request, 'notifications/email_templates.html')

@login_required
def webmail(request):
    user = request.user
    User = get_user_model()
    
    # Students can only view their own emails
    if user.role == 'student':
        emails = SentEmail.objects.filter(recipient=user.email).order_by('-sent_at')
        email_list = None
        selected_email = user.email
        selected_student = getattr(user, 'student_profile', None)
    else:
        # Recruiters, officers, admins can view any student's email inbox
        students = User.objects.filter(role='student').order_by('username')
        selected_email = request.GET.get('email', '')
        
        # Default to Sam Jarvis email if not chosen
        if not selected_email:
            sam_user = User.objects.filter(email='samjarvis890@gmail.com').first()
            if sam_user:
                selected_email = sam_user.email
            elif students.exists():
                selected_email = students.first().email
                
        emails = SentEmail.objects.filter(recipient=selected_email).order_by('-sent_at')
        email_list = []
        for u in students:
            full_name = u.get_full_name().strip()
            if not full_name:
                display_name = u.username
            elif len(full_name) <= 2:
                display_name = f"{u.username} ({full_name})"
            else:
                display_name = f"{full_name} ({u.username})"
            email_list.append({'email': u.email, 'name': display_name})

        selected_student = None
        if selected_email:
            target_user = User.objects.filter(email=selected_email).first()
            if target_user and hasattr(target_user, 'student_profile'):
                selected_student = target_user.student_profile

    # Handle viewing a specific email content in the detail pane
    active_email_id = request.GET.get('id')
    active_email = None
    if active_email_id:
        active_email = emails.filter(pk=active_email_id).first()
    if not active_email and emails.exists():
        active_email = emails.first()

    context = {
        'emails': emails,
        'selected_email': selected_email,
        'email_list': email_list,
        'active_email': active_email,
        'selected_student': selected_student,
        'from_email': getattr(settings, 'DEFAULT_FROM_EMAIL', 'placement@placeportal.edu'),
    }
    return render(request, 'notifications/webmail.html', context)

@login_required
def send_real_email(request, pk):
    if request.user.role not in ['admin', 'officer', 'company']:
        messages.error(request, "Permission denied.")
        return redirect('notifications:webmail')
        
    email_obj = get_object_or_404(SentEmail, pk=pk)
    
    if request.method == 'POST':
        try:
            from django.core.mail.backends.smtp import EmailBackend as SmtpBackend
            from django.core.mail import EmailMultiAlternatives
            from django.conf import settings
            import re
            
            backend = SmtpBackend(
                host=settings.EMAIL_HOST,
                port=settings.EMAIL_PORT,
                username=settings.EMAIL_HOST_USER,
                password=settings.EMAIL_HOST_PASSWORD,
                use_tls=settings.EMAIL_USE_TLS,
                timeout=settings.EMAIL_TIMEOUT,
                fail_silently=False
            )
            
            plain_body = email_obj.body
            if '<' in plain_body and '>' in plain_body:
                plain_body = re.sub(r'<[^>]+>', ' ', plain_body)
                plain_body = re.sub(r'\s+', ' ', plain_body).strip()
                
            msg = EmailMultiAlternatives(
                subject=email_obj.subject,
                body=plain_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[email_obj.recipient],
                connection=backend
            )
            if '<' in email_obj.body and '>' in email_obj.body:
                msg.attach_alternative(email_obj.body, "text/html")
                
            sent_count = msg.send(fail_silently=False)
            if sent_count > 0:
                messages.success(request, f"Email successfully dispatched to student's real inbox: {email_obj.recipient}")
            else:
                messages.warning(request, f"Email could not be delivered to {email_obj.recipient}.")
        except Exception as e:
            messages.error(request, f"Failed to send email to {email_obj.recipient}: {e}. Make sure EMAIL_HOST_USER and EMAIL_HOST_PASSWORD (Gmail 16-character App Password) are set in .env or Render environment.")
            
    from django.urls import reverse
    return redirect(f"{reverse('notifications:webmail')}?email={email_obj.recipient}&id={email_obj.pk}")

