from django.shortcuts import render, redirect
from django.contrib import messages
from django.conf import settings
from django.contrib.auth import authenticate, login, logout, get_user_model
from django.contrib.auth.decorators import login_required
from django_email_verification import send_email
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import reverse

from .forms import UserCreateForm, UserLoginForm, UserUpdateForm

# type hinting
from django.http import HttpRequest


User = get_user_model()

# FIXME: fix and refactor account app, implement additional functionality

# NOTE: accounts templates stored in (that you can use if you name your app accounts): django\contrib\admin\templates\registration
 # but I am make custom template for password resetting

def login_destination(request):
    candidate = request.POST.get('next') or request.GET.get('next') or request.session.get('login_next')
    if candidate and url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        request.session['login_next'] = candidate
        return candidate
    return reverse('account:dashboard')


def register_user(request: HttpRequest):
    destination = login_destination(request)
    form = UserCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save(commit=False)
        user.is_active = not settings.EMAIL_VERIFICATION_REQUIRED
        user.save()
        if settings.EMAIL_VERIFICATION_REQUIRED:
            send_email(user)
            return redirect('account:email-verification-sent')
        messages.success(request, "Account created. Log in to continue.")
        return redirect('account:login')
    return render(request, 'account/registration/register.html', {
        'form': form, 'next': destination,
    })


def login_user(request: HttpRequest):
    destination = login_destination(request)
    if request.user.is_authenticated:
        request.session.pop('login_next', None)
        return redirect(destination)
    form = UserLoginForm()
    if request.method == 'POST':
        username = request.POST.get('username', '')
        password = request.POST.get('password', '')
        user = authenticate(request=request, username=username, password=password)
        if user is not None:
            login(request=request, user=user)
            request.session.pop('login_next', None)
            return redirect(destination)
        pending = User.objects.filter(username=username, is_active=False).first()
        if pending is not None and pending.check_password(password):
            messages.info(request, "Please verify your email before logging in. Check your inbox for the confirmation link.")
        else:
            messages.info(request, "Username or password is incorrect.")
    return render(request, 'account/login/login.html', {'form': form, 'next': destination})


def logout_user(request: HttpRequest):
    logout(request)
    return redirect('shop:products')


# Dashboard
@login_required(login_url='account:login')
def dashboard_user(request: HttpRequest):
    return render(request, 'account/dashboard/dashboard.html')


@login_required(login_url='account:login')
def profile_user_management(request: HttpRequest):

    if request.method == 'POST':
        form = UserUpdateForm(request.POST, instance=request.user)

        if form.is_valid():
            form.save()
            return redirect('account:dashboard')
    else:
        form = UserUpdateForm(instance=request.user)
        
    context = {'form': form}
    return render(request, 'account/dashboard/profile_management.html', context)
    


@login_required(login_url='account:login')
def delete_user(request: HttpRequest):
    user = User.objects.filter(id=request.user.id)
    if request.method == 'POST':
        user.delete()
        return redirect('shop:products')
    
    return render(request, 'account/dashboard/account_delete.html')
