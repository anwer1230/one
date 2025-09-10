
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
تطبيق مراقبة التليجرام المدمج في ملف واحد
مركز سرعة انجاز للخدمات الطلابية والأكاديمية
"""

import os
import json
import uuid
import time
import logging
import asyncio
import threading
import queue
from threading import Lock
from flask import Flask, session, request, render_template_string, jsonify, redirect
from flask_socketio import SocketIO, emit, join_room, leave_room
from telethon import TelegramClient, events
from telethon.errors import SessionPasswordNeededError, PhoneCodeExpiredError, PhoneCodeInvalidError, PasswordHashInvalidError
from telethon.sessions import StringSession

# تكوين السجلات
logging.basicConfig(
    level=logging.INFO, 
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('telegram_single_app.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

# إنشاء التطبيق
app = Flask(__name__)
app.secret_key = os.environ.get("SINGLE_APP_SECRET", os.urandom(24))

# إعداد SocketIO
socketio = SocketIO(
    app, 
    cors_allowed_origins="*",
    async_mode='threading',
    ping_timeout=20, 
    ping_interval=10,
    logger=False, 
    engineio_logger=False
)

# إعدادات النظام
SINGLE_SESSIONS_DIR = "single_app_sessions"
if not os.path.exists(SINGLE_SESSIONS_DIR):
    os.makedirs(SINGLE_SESSIONS_DIR)

SINGLE_USERS = {}
SINGLE_USERS_LOCK = Lock()
SINGLE_ADMIN_PASSWORD = os.environ.get("SINGLE_ADMIN_PASSWORD", "single_admin123")

# بيانات Telegram API
SINGLE_API_ID = os.environ.get('TELEGRAM_API_ID')
SINGLE_API_HASH = os.environ.get('TELEGRAM_API_HASH')

if not SINGLE_API_ID or not SINGLE_API_HASH:
    logger.error("❌ يجب إضافة TELEGRAM_API_ID و TELEGRAM_API_HASH في متغيرات البيئة")

# HTML Templates مدمجة
INDEX_HTML = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>مركز سرعة انجاز للخدمات الطلابية والأكاديمية - التطبيق المدمج</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" rel="stylesheet">
    <style>
        .header-title {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 25px;
            border-radius: 15px;
            margin-bottom: 20px;
            text-align: center;
            box-shadow: 0 8px 32px rgba(31, 38, 135, 0.37);
        }
        .whatsapp-link {
            color: #25D366;
            text-decoration: none;
            font-weight: bold;
            transition: all 0.3s ease;
        }
        .whatsapp-link:hover {
            color: #128C7E;
            transform: scale(1.05);
        }
        .log-container {
            height: 300px;
            overflow-y: auto;
            background: #f8f9fa;
            border: 1px solid #dee2e6;
            border-radius: 5px;
            padding: 10px;
        }
        .console-container {
            height: 250px;
            overflow-y: auto;
            background: #212529;
            border: 1px solid #dee2e6;
            border-radius: 5px;
            padding: 10px;
            color: #28a745;
            font-family: 'Courier New', monospace;
        }
        .log-entry {
            margin-bottom: 5px;
            padding: 5px;
            border-radius: 3px;
        }
        .log-success {
            background: #d1e7dd;
            color: #0f5132;
        }
        .log-error {
            background: #f8d7da;
            color: #842029;
        }
        .log-warning {
            background: #fff3cd;
            color: #664d03;
        }
        .log-info {
            background: #cff4fc;
            color: #055160;
        }
        .log-time {
            font-weight: bold;
            margin-right: 5px;
        }
        .console-line {
            margin-bottom: 2px;
            font-size: 12px;
        }
        .monitoring-status {
            position: fixed;
            top: 20px;
            right: 20px;
            z-index: 1050;
        }
        .alert-popup {
            position: fixed;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            z-index: 2000;
            min-width: 400px;
            max-width: 600px;
            border-radius: 10px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.3);
        }
        .keyword-alert {
            animation: alertBounce 0.5s ease-in-out;
        }
        @keyframes alertBounce {
            0% { transform: translate(-50%, -50%) scale(0.8); opacity: 0; }
            50% { transform: translate(-50%, -50%) scale(1.1); opacity: 0.8; }
            100% { transform: translate(-50%, -50%) scale(1); opacity: 1; }
        }
        @media (max-width: 768px) {
            .container-fluid {
                padding: 10px;
            }
            .card-body {
                padding: 15px;
            }
            .log-container, .console-container {
                height: 200px;
            }
            .header-title {
                padding: 20px;
            }
            .header-title h2 {
                font-size: 1.5rem;
            }
            .alert-popup {
                min-width: 90vw;
                max-width: 95vw;
            }
        }
    </style>
</head>
<body>
    <div class="container-fluid mt-4">
        <div id="alertContainer"></div>
        
        <div class="monitoring-status">
            <span id="monitoringIndicator" class="badge bg-secondary">
                <i class="fas fa-circle"></i> غير نشط
            </span>
        </div>

        <div class="header-title">
            <h2 class="mb-3">
                <i class="fas fa-graduation-cap me-2"></i>
                📚 مركز سرعة انجاز - التطبيق المدمج
            </h2>
            <h4 class="mb-3">للخدمات الطلابية والأكاديمية</h4>
            <p class="mb-2">
                <i class="fab fa-whatsapp me-2"></i>
                واتساب: 
                <a href="https://wa.me/+966510349663" class="whatsapp-link" target="_blank">
                    +966510349663
                </a>
            </p>
            <div class="mt-3">
                <small id="connectionStatus" class="badge bg-secondary">
                    {% if connection_status == 'connected' %}
                        <i class="fas fa-circle text-success"></i> متصل
                    {% else %}
                        <i class="fas fa-circle text-danger"></i> غير متصل
                    {% endif %}
                </small>
            </div>
        </div>

        <div class="row">
            <div class="col-lg-6 mb-4">
                <div class="card">
                    <div class="card-header bg-primary text-white text-center">
                        <h2 class="mb-1">
                            <i class="fas fa-telegram-plane me-2"></i>
                            تسجيل الدخول
                        </h2>
                        <small id="connectionStatusHeader" class="badge bg-secondary">
                            {% if connection_status == 'connected' %}
                                <i class="fas fa-circle text-success"></i> متصل
                            {% else %}
                                <i class="fas fa-circle text-danger"></i> غير متصل
                            {% endif %}
                        </small>
                    </div>
                    <div class="card-body">
                        <form id="loginForm">
                            <div class="mb-3">
                                <label for="phone" class="form-label">رقم الهاتف</label>
                                <input type="tel" class="form-control" id="phone"
                                        placeholder="+966xxxxxxxxx"
                                        value="{{ settings.phone or '' }}"
                                       required>
                                <div class="form-text">أدخل رقم الهاتف مع رمز الدولة</div>
                            </div>

                            <div class="mb-3" id="passwordDiv" style="display: none;">
                                <label for="password" class="form-label">كلمة مرور التليجرام (اختيارية)</label>
                                <input type="password" class="form-control" id="password"
                                        placeholder="كلمة المرور للتحقق الثنائي">
                            </div>

                            <div class="row">
                                <div class="col-md-6 mb-2">
                                    <button type="submit" class="btn btn-primary w-100" id="loginBtn">
                                        <i class="fas fa-sign-in-alt me-2"></i>
                                        تسجيل الدخول
                                    </button>
                                </div>
                                <div class="col-md-3 mb-2">
                                    <button type="button" class="btn btn-warning w-100" id="resetBtn" style="display: none;">
                                        <i class="fas fa-redo me-1"></i>
                                        إعادة تعيين
                                    </button>
                                </div>
                                <div class="col-md-3 mb-2">
                                    <button type="button" class="btn btn-danger w-100" id="logoutBtn" style="display: none;">
                                        <i class="fas fa-sign-out-alt me-1"></i>
                                        خروج
                                    </button>
                                </div>
                            </div>
                        </form>

                        <form id="verifyForm" style="display: none;">
                            <div class="mb-3">
                                <label for="verificationCode" class="form-label">كود التحقق</label>
                                <input type="text" class="form-control" id="verificationCode"
                                        placeholder="أدخل كود التحقق المرسل">
                            </div>
                            <button type="submit" class="btn btn-success w-100">
                                <i class="fas fa-check me-2"></i>
                                تأكيد الكود
                            </button>
                        </form>

                        <form id="passwordForm" style="display: none;">
                            <div class="mb-3">
                                <label for="twoFactorPassword" class="form-label">كلمة مرور التحقق الثنائي</label>
                                <input type="password" class="form-control" id="twoFactorPassword"
                                        placeholder="أدخل كلمة المرور">
                            </div>
                            <button type="submit" class="btn btn-success w-100">
                                <i class="fas fa-unlock me-2"></i>
                                تأكيد كلمة المرور
                            </button>
                        </form>
                    </div>
                </div>

                <div class="card mt-3">
                    <div class="card-header bg-info text-white">
                        <h5 class="mb-0">
                            <i class="fas fa-chart-bar me-2"></i>
                            إحصائيات الإرسال
                        </h5>
                    </div>
                    <div class="card-body">
                        <div class="row text-center">
                            <div class="col-6">
                                <h3 class="text-success" id="sentCount">0</h3>
                                <small>رسائل مرسلة</small>
                            </div>
                            <div class="col-6">
                                <h3 class="text-danger" id="errorCount">0</h3>
                                <small>أخطاء</small>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <div class="col-lg-6 mb-4">
                <div class="card">
                    <div class="card-header bg-success text-white">
                        <h5 class="mb-0">
                            <i class="fas fa-cog me-2"></i>
                            إعدادات المراقبة والإرسال
                        </h5>
                    </div>
                    <div class="card-body">
                        <form id="settingsForm">
                            <div class="mb-3">
                                <label for="message" class="form-label">الرسالة</label>
                                <textarea class="form-control" id="message" rows="3"
                                          placeholder="اكتب الرسالة المراد إرسالها">{{ settings.message or '' }}</textarea>
                            </div>

                            <div class="mb-3">
                                <label for="groups" class="form-label">مجموعات الإرسال</label>
                                <textarea class="form-control" id="groups" rows="4"
                                          placeholder="ضع كل مجموعة في سطر منفصل (@username أو اسم المجموعة)">{{ '\\n'.join(settings.groups or []) }}</textarea>
                                <div class="form-text">
                                    📤 هذه المجموعات للإرسال فقط - المراقبة تشمل كامل الحساب تلقائياً
                                </div>
                            </div>

                            <div class="mb-3">
                                <label for="watchWords" class="form-label">كلمات المراقبة (اختيارية)</label>
                                <textarea class="form-control" id="watchWords" rows="3"
                                          placeholder="ضع كل كلمة في سطر منفصل (اتركها فارغة لمراقبة كل الرسائل)">{{ '\\n'.join(settings.watch_words or []) }}</textarea>
                                <div class="form-text">
                                    ⚠️ المراقبة تشمل كامل المجموعات والمحادثات في الحساب
                                    <br>🔹 إذا حددت كلمات: سيتم التنبيه عند ورود هذه الكلمات فقط
                                    <br>🔹 إذا تركتها فارغة: سيتم التنبيه لكل الرسائل الجديدة
                                </div>
                            </div>

                            <div class="mb-3">
                                <label for="sendType" class="form-label">نوع الإرسال</label>
                                <select class="form-select" id="sendType">
                                    <option value="manual" {{ 'selected' if settings.send_type == 'manual' else '' }}>يدوي</option>
                                    <option value="scheduled" {{ 'selected' if settings.send_type == 'scheduled' else '' }}>مجدول</option>
                                </select>
                            </div>

                            <div class="mb-3" id="intervalDiv" style="{{ 'display: none;' if settings.send_type != 'scheduled' else '' }}">
                                <label for="intervalSeconds" class="form-label">فترة الإرسال (بالثواني)</label>
                                <input type="number" class="form-control" id="intervalSeconds"
                                       value="{{ settings.interval_seconds or 3600 }}" min="60">
                                <div class="form-text">الحد الأدنى: 60 ثانية</div>
                            </div>

                            <div class="row">
                                <div class="col-md-6 mb-2">
                                    <button type="submit" class="btn btn-success w-100">
                                        <i class="fas fa-save me-2"></i>
                                        حفظ الإعدادات
                                    </button>
                                </div>
                                <div class="col-md-6 mb-2">
                                    <button type="button" class="btn btn-primary w-100" id="sendNowBtn">
                                        <i class="fas fa-paper-plane me-2"></i>
                                        إرسال الآن
                                    </button>
                                </div>
                            </div>
                        </form>

                        <div class="row mt-3">
                            <div class="col-md-6 mb-2">
                                <button class="btn btn-warning w-100" id="startMonitoringBtn">
                                    <i class="fas fa-play me-2"></i>
                                    بدء المراقبة
                                </button>
                            </div>
                            <div class="col-md-6 mb-2">
                                <button class="btn btn-danger w-100" id="stopMonitoringBtn" style="display: none;">
                                    <i class="fas fa-stop me-2"></i>
                                    إيقاف المراقبة
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <div class="row">
            <div class="col-lg-6 mb-4">
                <div class="card">
                    <div class="card-header bg-dark text-white">
                        <h5 class="mb-0">
                            <i class="fas fa-list me-2"></i>
                            سجل العمليات
                        </h5>
                    </div>
                    <div class="card-body p-0">
                        <div id="logContainer" class="log-container"></div>
                    </div>
                </div>
            </div>

            <div class="col-lg-6 mb-4">
                <div class="card">
                    <div class="card-header bg-secondary text-white">
                        <h5 class="mb-0">
                            <i class="fas fa-terminal me-2"></i>
                            وحدة التحكم
                        </h5>
                    </div>
                    <div class="card-body p-0">
                        <div id="consoleContainer" class="console-container"></div>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
    <script src="https://cdn.socket.io/4.0.0/socket.io.min.js"></script>
    <script>
        // JavaScript code embedded
        let socket;
        let isConnected = false;
        let isMonitoring = false;
        let alertSoundEnabled = true;

        document.addEventListener('DOMContentLoaded', function() {
            initializeSocket();
            initializeEventListeners();
            loadStats();
            checkLoginStatus();

            ['message', 'groups', 'watchWords', 'sendType', 'intervalSeconds'].forEach(id => {
                const element = document.getElementById(id);
                if (element) {
                    element.addEventListener('input', debounce(autoSaveSettings, 1000));
                }
            });
        });

        function initializeSocket() {
            socket = io();

            socket.on('connect', function() {
                console.log('Connected to server');
                isConnected = true;
                addConsoleLog('Connected to server', 'success');
            });

            socket.on('disconnect', function() {
                console.log('Disconnected from server');
                isConnected = false;
                addConsoleLog('Disconnected from server', 'error');
            });

            socket.on('connection_status', function(data) {
                updateConnectionStatus(data.status);
            });

            socket.on('log_update', function(data) {
                addLogEntry(data.message);
            });

            socket.on('console_log', function(data) {
                addConsoleLog(data.message);
            });

            socket.on('stats_update', function(data) {
                updateStats(data);
            });

            socket.on('heartbeat', function(data) {
                updateMonitoringStatus(data);
            });

            socket.on('login_status', function(data) {
                console.log('Login status received:', data);
                updateLoginState(data.logged_in);
                updateMonitoringButtons(data.is_running);

                if (data.awaiting_code) {
                    showVerificationForm();
                    showAlert('تم إرسال كود التحقق - تحقق من رسائل تيليجرام', 'info');
                } else if (data.awaiting_password) {
                    showPasswordForm();
                    showAlert('يرجى إدخال كلمة مرور التحقق الثنائي', 'info');
                }

                if (data.connected) {
                    updateConnectionStatus('connected');
                } else {
                    updateConnectionStatus('disconnected');
                }
            });

            socket.on('keyword_alert', function(data) {
                showKeywordAlert(data);
                playAlertSound();
                addLogEntry(`🚨 تنبيه فوري: "${data.keyword}" في ${data.group}`, 'warning');
            });
        }

        function initializeEventListeners() {
            document.getElementById('loginForm').addEventListener('submit', handleLogin);
            document.getElementById('verifyForm').addEventListener('submit', handleVerification);
            document.getElementById('passwordForm').addEventListener('submit', handlePasswordVerification);
            document.getElementById('settingsForm').addEventListener('submit', handleSettingsSave);
            document.getElementById('sendNowBtn').addEventListener('click', handleSendNow);
            document.getElementById('startMonitoringBtn').addEventListener('click', handleStartMonitoring);
            document.getElementById('stopMonitoringBtn').addEventListener('click', handleStopMonitoring);
            document.getElementById('resetBtn').addEventListener('click', handleReset);
            document.getElementById('logoutBtn').addEventListener('click', handleLogout);

            document.getElementById('sendType').addEventListener('change', function() {
                const intervalDiv = document.getElementById('intervalDiv');
                if (this.value === 'scheduled') {
                    intervalDiv.style.display = 'block';
                } else {
                    intervalDiv.style.display = 'none';
                }
            });
        }

        async function handleLogin(e) {
            e.preventDefault();

            const phone = document.getElementById('phone').value.trim();
            const password = document.getElementById('password').value.trim();

            if (!phone) {
                showAlert('يرجى إدخال رقم الهاتف', 'warning');
                return;
            }

            const loginBtn = document.getElementById('loginBtn');
            const originalText = loginBtn.innerHTML;

            try {
                setButtonLoading(loginBtn, 'جاري تسجيل الدخول...');

                const response = await fetch('/single/api/save_login', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        phone: phone,
                        password: password
                    })
                });

                const data = await response.json();

                if (data.success) {
                    if (data.code_required) {
                        showVerificationForm();
                        showAlert('تم إرسال كود التحقق إلى هاتفك', 'info');
                    } else {
                        showAlert('تم تسجيل الدخول بنجاح', 'success');
                        updateLoginState(true);
                    }
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                console.error('Login error:', error);
                showAlert('حدث خطأ أثناء تسجيل الدخول', 'error');
            } finally {
                resetButtonLoading(loginBtn, originalText);
            }
        }

        async function handleVerification(e) {
            e.preventDefault();
            const code = document.getElementById('verificationCode').value.trim();
            if (!code) {
                showAlert('يرجى إدخال كود التحقق', 'warning');
                return;
            }

            try {
                const response = await fetch('/single/api/verify_code', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ code: code })
                });

                const data = await response.json();
                if (data.success) {
                    if (data.password_required) {
                        showPasswordForm();
                        showAlert('يرجى إدخال كلمة مرور التحقق الثنائي', 'info');
                    } else {
                        showAlert('تم التحقق بنجاح', 'success');
                        updateLoginState(true);
                        hideVerificationForms();
                    }
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('حدث خطأ أثناء التحقق', 'error');
            }
        }

        async function handlePasswordVerification(e) {
            e.preventDefault();
            const password = document.getElementById('twoFactorPassword').value.trim();
            if (!password) {
                showAlert('يرجى إدخال كلمة المرور', 'warning');
                return;
            }

            try {
                const response = await fetch('/single/api/verify_code', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ password: password })
                });

                const data = await response.json();
                if (data.success) {
                    showAlert('تم التحقق بنجاح', 'success');
                    updateLoginState(true);
                    hideVerificationForms();
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('حدث خطأ أثناء التحقق', 'error');
            }
        }

        async function handleSettingsSave(e) {
            e.preventDefault();
            const settings = {
                message: document.getElementById('message').value.trim(),
                groups: document.getElementById('groups').value.trim(),
                watch_words: document.getElementById('watchWords').value.trim(),
                send_type: document.getElementById('sendType').value,
                interval_seconds: parseInt(document.getElementById('intervalSeconds').value) || 3600
            };

            if (!settings.message) {
                showAlert('يرجى إدخال الرسالة', 'warning');
                return;
            }

            if (!settings.groups) {
                showAlert('يرجى إدخال المجموعات', 'warning');
                return;
            }

            try {
                const response = await fetch('/single/api/save_settings', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(settings)
                });

                const data = await response.json();
                if (data.success) {
                    showAlert('تم حفظ الإعدادات بنجاح', 'success');
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('حدث خطأ أثناء حفظ الإعدادات', 'error');
            }
        }

        async function handleSendNow() {
            if (!confirm('هل تريد إرسال الرسالة الآن؟')) return;

            const sendBtn = document.getElementById('sendNowBtn');
            const originalText = sendBtn.innerHTML;

            try {
                setButtonLoading(sendBtn, 'جاري الإرسال...');
                const response = await fetch('/single/api/send_now', { method: 'POST' });
                const data = await response.json();

                if (data.success) {
                    showAlert('بدأ الإرسال الفوري', 'success');
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('حدث خطأ أثناء الإرسال', 'error');
            } finally {
                resetButtonLoading(sendBtn, originalText);
            }
        }

        async function handleStartMonitoring() {
            const startBtn = document.getElementById('startMonitoringBtn');
            const originalText = startBtn.innerHTML;

            try {
                setButtonLoading(startBtn, 'جاري البدء...');
                const response = await fetch('/single/api/start_monitoring', { method: 'POST' });
                const data = await response.json();

                if (data.success) {
                    showAlert('بدأت المراقبة المحسنة', 'success');
                    updateMonitoringButtons(true);
                    isMonitoring = true;
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('حدث خطأ أثناء بدء المراقبة', 'error');
            } finally {
                resetButtonLoading(startBtn, originalText);
            }
        }

        async function handleStopMonitoring() {
            try {
                const response = await fetch('/single/api/stop_monitoring', { method: 'POST' });
                const data = await response.json();

                if (data.success) {
                    showAlert('تم إيقاف المراقبة', 'info');
                    updateMonitoringButtons(false);
                    isMonitoring = false;
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('حدث خطأ أثناء إيقاف المراقبة', 'error');
            }
        }

        function showKeywordAlert(data) {
            const alertContainer = document.getElementById('alertContainer');
            const alertDiv = document.createElement('div');
            alertDiv.className = 'alert alert-warning alert-dismissible fade show keyword-alert alert-popup';
            alertDiv.innerHTML = `
                <div class="d-flex align-items-center">
                    <div class="me-3">
                        <i class="fas fa-exclamation-triangle fa-2x text-warning"></i>
                    </div>
                    <div class="flex-grow-1">
                        <h5 class="alert-heading mb-2">🚨 تنبيه فوري - كلمة مراقبة</h5>
                        <p class="mb-1"><strong>الكلمة:</strong> ${data.keyword}</p>
                        <p class="mb-1"><strong>المجموعة:</strong> ${data.group}</p>
                        <p class="mb-1"><strong>المرسل:</strong> ${data.sender}</p>
                        <p class="mb-1"><strong>الوقت:</strong> ${data.message_time}</p>
                        <p class="mb-0"><strong>الرسالة:</strong> ${data.message}</p>
                    </div>
                </div>
                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
            `;
            alertContainer.appendChild(alertDiv);
            setTimeout(() => { if (alertDiv.parentNode) alertDiv.remove(); }, 10000);
        }

        function updateConnectionStatus(status) {
            const statusElements = document.querySelectorAll('#connectionStatus, #connectionStatusHeader');
            statusElements.forEach(element => {
                if (status === 'connected') {
                    element.innerHTML = '<i class="fas fa-circle text-success"></i> متصل';
                    element.className = 'badge bg-success';
                } else {
                    element.innerHTML = '<i class="fas fa-circle text-danger"></i> غير متصل';
                    element.className = 'badge bg-danger';
                }
            });
        }

        function updateMonitoringStatus(data) {
            const indicator = document.getElementById('monitoringIndicator');
            if (data.status === 'active') {
                indicator.innerHTML = '<i class="fas fa-eye text-success"></i> مراقبة شاملة للكلمات نشطة';
                indicator.className = 'badge bg-success';
            } else {
                indicator.innerHTML = '<i class="fas fa-search text-info"></i> مراقبة شاملة لكامل الرسائل نشطة';
                indicator.className = 'badge bg-info';
            }
        }

        function updateMonitoringButtons(isRunning) {
            const startBtn = document.getElementById('startMonitoringBtn');
            const stopBtn = document.getElementById('stopMonitoringBtn');

            if (isRunning) {
                startBtn.style.display = 'none';
                stopBtn.style.display = 'block';
            } else {
                startBtn.style.display = 'block';
                stopBtn.style.display = 'none';
            }
        }

        function updateLoginState(loggedIn) {
            const loginBtn = document.getElementById('loginBtn');
            const resetBtn = document.getElementById('resetBtn');
            const logoutBtn = document.getElementById('logoutBtn');

            if (loggedIn) {
                loginBtn.style.display = 'none';
                resetBtn.style.display = 'block';
                logoutBtn.style.display = 'block';
            } else {
                loginBtn.style.display = 'block';
                resetBtn.style.display = 'none';
                logoutBtn.style.display = 'none';
            }
        }

        function showVerificationForm() {
            document.getElementById('loginForm').style.display = 'none';
            document.getElementById('verifyForm').style.display = 'block';
        }

        function showPasswordForm() {
            document.getElementById('verifyForm').style.display = 'none';
            document.getElementById('passwordForm').style.display = 'block';
        }

        function hideVerificationForms() {
            document.getElementById('verifyForm').style.display = 'none';
            document.getElementById('passwordForm').style.display = 'none';
            document.getElementById('loginForm').style.display = 'block';
        }

        function addLogEntry(message, type = 'info') {
            const logContainer = document.getElementById('logContainer');
            const timestamp = new Date().toLocaleTimeString('ar-SA');

            const logEntry = document.createElement('div');
            logEntry.className = `log-entry log-${type}`;
            logEntry.innerHTML = `<span class="log-time">${timestamp}</span> ${message}`;

            logContainer.appendChild(logEntry);
            logContainer.scrollTop = logContainer.scrollHeight;

            if (logContainer.children.length > 100) {
                logContainer.removeChild(logContainer.firstChild);
            }
        }

        function addConsoleLog(message, type = 'info') {
            const consoleContainer = document.getElementById('consoleContainer');
            const timestamp = new Date().toLocaleTimeString('ar-SA');

            const consoleLine = document.createElement('div');
            consoleLine.className = 'console-line';

            let prefix = '';
            switch (type) {
                case 'success': prefix = '[SUCCESS]'; break;
                case 'error': prefix = '[ERROR]'; break;
                case 'warning': prefix = '[WARNING]'; break;
                default: prefix = '[INFO]';
            }

            consoleLine.textContent = `${timestamp} ${prefix} ${message}`;
            consoleContainer.appendChild(consoleLine);
            consoleContainer.scrollTop = consoleContainer.scrollHeight;

            if (consoleContainer.children.length > 100) {
                consoleContainer.removeChild(consoleContainer.firstChild);
            }
        }

        function showAlert(message, type = 'info') {
            const alertContainer = document.getElementById('alertContainer');

            let alertClass = 'alert-info';
            let icon = 'fas fa-info-circle';

            switch (type) {
                case 'success':
                    alertClass = 'alert-success';
                    icon = 'fas fa-check-circle';
                    break;
                case 'error':
                    alertClass = 'alert-danger';
                    icon = 'fas fa-exclamation-circle';
                    break;
                case 'warning':
                    alertClass = 'alert-warning';
                    icon = 'fas fa-exclamation-triangle';
                    break;
            }

            const alertDiv = document.createElement('div');
            alertDiv.className = `alert ${alertClass} alert-dismissible fade show`;
            alertDiv.innerHTML = `
                <i class="${icon} me-2"></i>
                ${message}
                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
            `;

            alertContainer.appendChild(alertDiv);
            setTimeout(() => { if (alertDiv.parentNode) alertDiv.remove(); }, 5000);
        }

        function setButtonLoading(button, text) {
            button.disabled = true;
            button.innerHTML = `<span class="spinner-border spinner-border-sm me-2"></span> ${text}`;
        }

        function resetButtonLoading(button, originalText) {
            button.disabled = false;
            button.innerHTML = originalText;
        }

        function debounce(func, wait) {
            let timeout;
            return function executedFunction(...args) {
                const later = () => {
                    clearTimeout(timeout);
                    func(...args);
                };
                clearTimeout(timeout);
                timeout = setTimeout(later, wait);
            };
        }

        function playAlertSound() {
            if (alertSoundEnabled) {
                try {
                    const audioContext = new (window.AudioContext || window.webkitAudioContext)();
                    const oscillator = audioContext.createOscillator();
                    const gainNode = audioContext.createGain();

                    oscillator.connect(gainNode);
                    gainNode.connect(audioContext.destination);

                    oscillator.frequency.value = 800;
                    oscillator.type = 'sine';

                    gainNode.gain.setValueAtTime(0.3, audioContext.currentTime);
                    gainNode.gain.exponentialRampToValueAtTime(0.01, audioContext.currentTime + 0.5);

                    oscillator.start(audioContext.currentTime);
                    oscillator.stop(audioContext.currentTime + 0.5);
                } catch (error) {
                    console.log('Audio not supported');
                }
            }
        }

        function autoSaveSettings() {
            const settings = {
                message: document.getElementById('message').value.trim(),
                groups: document.getElementById('groups').value.trim(),
                watch_words: document.getElementById('watchWords').value.trim(),
                send_type: document.getElementById('sendType').value,
                interval_seconds: parseInt(document.getElementById('intervalSeconds').value) || 3600
            };

            fetch('/single/api/save_settings', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(settings)
            }).catch(error => console.error('Auto-save error:', error));
        }

        async function loadStats() {
            try {
                const response = await fetch('/single/api/get_stats');
                const data = await response.json();
                updateStats(data);
            } catch (error) {
                console.error('Error loading stats:', error);
            }
        }

        function updateStats(data) {
            document.getElementById('sentCount').textContent = data.sent || 0;
            document.getElementById('errorCount').textContent = data.errors || 0;
        }

        async function checkLoginStatus() {
            try {
                const response = await fetch('/single/api/get_login_status');
                const data = await response.json();

                updateLoginState(data.logged_in);
                updateMonitoringButtons(data.is_running);

                if (data.is_running) {
                    isMonitoring = true;
                }
            } catch (error) {
                console.error('Error checking login status:', error);
            }
        }

        async function handleReset() {
            if (!confirm('هل تريد إعادة تعيين جلسة تسجيل الدخول؟')) return;

            try {
                const response = await fetch('/single/api/reset_login', { method: 'POST' });
                const data = await response.json();

                if (data.success) {
                    showAlert('تم إعادة تعيين جلسة تسجيل الدخول', 'success');
                    updateLoginState(false);
                    updateMonitoringButtons(false);
                    hideVerificationForms();
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('حدث خطأ أثناء إعادة التعيين', 'error');
            }
        }

        async function handleLogout() {
            if (!confirm('هل تريد تسجيل الخروج وحذف جميع البيانات؟')) return;

            try {
                const response = await fetch('/single/api/logout', { method: 'POST' });
                const data = await response.json();

                if (data.success) {
                    showAlert('تم تسجيل الخروج بنجاح', 'success');
                    updateLoginState(false);
                    updateMonitoringButtons(false);
                    hideVerificationForms();

                    document.getElementById('phone').value = '';
                    document.getElementById('password').value = '';
                    document.getElementById('message').value = '';
                    document.getElementById('groups').value = '';
                    document.getElementById('watchWords').value = '';
                } else {
                    showAlert(data.message, 'error');
                }
            } catch (error) {
                showAlert('حدث خطأ أثناء تسجيل الخروج', 'error');
            }
        }
    </script>
</body>
</html>
"""

# نظام Queue للتنبيهات المحسن
class SingleAlertQueue:
    def __init__(self):
        self.queue = queue.Queue()
        self.running = False
        self.thread = None
    
    def start(self):
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._process_alerts, daemon=True)
            self.thread.start()
            logger.info("Single Alert queue processor started")
    
    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)
    
    def add_alert(self, user_id, alert_data):
        try:
            self.queue.put({
                'user_id': user_id,
                'alert_data': alert_data,
                'timestamp': time.time()
            }, timeout=1)
        except queue.Full:
            logger.warning(f"Single Alert queue full for user {user_id}")
    
    def _process_alerts(self):
        while self.running:
            try:
                alert = self.queue.get(timeout=1)
                self._send_alert(alert)
                self.queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Error processing single alert: {str(e)}")
    
    def _send_alert(self, alert):
        user_id = alert['user_id']
        alert_data = alert['alert_data']
        
        try:
            socketio.emit('keyword_alert', alert_data, to=user_id)
            socketio.emit('log_update', {
                "message": f"🚨 تنبيه فوري: '{alert_data['keyword']}' في {alert_data['group']}"
            }, to=user_id)
            
            self._send_to_saved_messages(user_id, alert_data)
            
        except Exception as e:
            logger.error(f"Failed to send single alert for user {user_id}: {str(e)}")
    
    def _send_to_saved_messages(self, user_id, alert_data):
        try:
            with SINGLE_USERS_LOCK:
                if user_id in SINGLE_USERS:
                    client_manager = SINGLE_USERS[user_id].get('client_manager')
                    if client_manager and client_manager.client:
                        notification_msg = f"""🚨 تنبيه فوري - مراقبة شاملة للحساب

📝 الكلمة المراقبة: {alert_data['keyword']}
📊 المصدر: {alert_data['group']}
👤 المرسل: {alert_data.get('sender', 'غير معروف')}
🕐 وقت الرسالة: {alert_data.get('message_time', '')}
🔗 معرف الرسالة: {alert_data.get('message_id', '')}

💬 نص الرسالة:
{alert_data.get('message', '')[:500]}{'...' if len(alert_data.get('message', '')) > 500 else ''}

--- تنبيه فوري من المراقبة الشاملة اللحظية لكامل الحساب"""
                        
                        if hasattr(client_manager, 'run_coroutine'):
                            client_manager.run_coroutine(
                                client_manager.client.send_message('me', notification_msg)
                            )
                        
                        logger.info(f"Single Alert sent to saved messages for user {user_id}")
        except Exception as e:
            logger.error(f"Failed to send to saved messages: {str(e)}")

single_alert_queue = SingleAlertQueue()

# إدارة الجلسات والإعدادات للتطبيق المدمج
def single_save_settings(user_id, settings):
    try:
        path = os.path.join(SINGLE_SESSIONS_DIR, f"{user_id}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=4)
        return True
    except Exception as e:
        logger.error(f"Error saving single settings for {user_id}: {str(e)}")
        return False

def single_load_settings(user_id):
    try:
        path = os.path.join(SINGLE_SESSIONS_DIR, f"{user_id}.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}
    except Exception as e:
        logger.error(f"Error loading single settings for {user_id}: {str(e)}")
        return {}

def single_load_all_sessions():
    logger.info("Loading existing single sessions...")
    session_count = 0
    
    with SINGLE_USERS_LOCK:
        try:
            for filename in os.listdir(SINGLE_SESSIONS_DIR):
                if filename.endswith('.json'):
                    user_id = filename.split('.')[0]
                    settings = single_load_settings(user_id)
                    
                    if settings and 'phone' in settings:
                        SINGLE_USERS[user_id] = {
                            'client_manager': None,
                            'settings': settings,
                            'thread': None,
                            'is_running': False,
                            'stats': {"sent": 0, "errors": 0},
                            'connected': False,
                            'authenticated': False,
                            'awaiting_code': False,
                            'awaiting_password': False,
                            'phone_code_hash': None,
                            'monitoring_active': False,
                            'event_handlers_registered': False
                        }
                        session_count += 1
                        logger.info(f"✓ Loaded single session for {user_id}")
        
        except Exception as e:
            logger.error(f"Error loading single sessions: {str(e)}")
    
    logger.info(f"Loaded {session_count} single sessions successfully")
    return session_count

# مدير التليجرام المحسن للتطبيق المدمج
class SingleTelegramClientManager:
    def __init__(self, user_id):
        self.user_id = user_id
        self.client = None
        self.loop = None
        self.thread = None
        self.stop_flag = threading.Event()
        self.is_ready = threading.Event()
        self.event_handlers_registered = False
        self.monitored_keywords = []
        self.monitored_groups = []
    
    def start_client_thread(self):
        if self.thread and self.thread.is_alive():
            return
        
        self.stop_flag.clear()
        self.is_ready.clear()
        self.thread = threading.Thread(target=self._run_client_loop, daemon=True)
        self.thread.start()
        
        if not self.is_ready.wait(timeout=30):
            raise Exception("Single Client initialization timeout")
    
    def _run_client_loop(self):
        try:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            
            session_file = os.path.join(SINGLE_SESSIONS_DIR, f"{self.user_id}_session.session")
            if SINGLE_API_ID and SINGLE_API_HASH:
                self.client = TelegramClient(session_file, int(SINGLE_API_ID), SINGLE_API_HASH)
            else:
                logger.error("Single API_ID or API_HASH not set")
                return
            
            self.loop.run_until_complete(self._client_main())
        
        except Exception as e:
            logger.error(f"Single Client thread error for {self.user_id}: {str(e)}")
        finally:
            if self.loop:
                self.loop.close()
    
    async def _client_main(self):
        try:
            if self.client:
                await self.client.connect()
                self.is_ready.set()
                
                await self._register_event_handlers()
                
                while not self.stop_flag.is_set():
                    await asyncio.sleep(1)
        
        except Exception as e:
            logger.error(f"Single Client main error: {str(e)}")
        finally:
            if self.client:
                await self.client.disconnect()
    
    async def _register_event_handlers(self):
        try:
            if self.event_handlers_registered or not self.client:
                return
            
            @self.client.on(events.NewMessage)
            async def new_message_handler(event):
                await self._handle_new_message(event)
            
            self.event_handlers_registered = True
            logger.info(f"Single Event handlers registered for user {self.user_id}")
            
        except Exception as e:
            logger.error(f"Failed to register single event handlers: {str(e)}")
    
    async def _handle_new_message(self, event):
        try:
            message = event.message
            if not message.text:
                return
            
            chat = await event.get_chat()
            chat_username = getattr(chat, 'username', None)
            chat_title = getattr(chat, 'title', None)
            
            group_identifier = None
            if chat_username:
                group_identifier = f"@{chat_username}"
            elif chat_title:
                group_identifier = chat_title
            elif hasattr(chat, 'first_name'):
                group_identifier = f"محادثة مع {chat.first_name}"
            else:
                group_identifier = f"محادثة {chat.id}"
            
            if self.monitored_keywords:
                message_lower = message.text.lower()
                for keyword in self.monitored_keywords:
                    keyword_lower = keyword.lower().strip()
                    if keyword_lower and keyword_lower in message_lower:
                        await self._trigger_keyword_alert(message, keyword, group_identifier, event)
            else:
                await self._trigger_keyword_alert(message, "رسالة جديدة", group_identifier, event)
        
        except Exception as e:
            logger.error(f"Error handling single new message: {str(e)}")
    
    async def _trigger_keyword_alert(self, message, keyword, group_identifier, event):
        try:
            sender_name = "غير معروف"
            try:
                sender = await event.get_sender()
                if sender:
                    sender_name = getattr(sender, 'first_name', '') or getattr(sender, 'username', '') or str(sender.id)
            except:
                pass
            
            alert_data = {
                "keyword": keyword,
                "group": group_identifier,
                "message": message.text[:200] + "..." if len(message.text) > 200 else message.text,
                "timestamp": time.strftime('%H:%M:%S'),
                "sender": sender_name,
                "message_time": time.strftime('%H:%M:%S', time.localtime(message.date.timestamp())),
                "message_id": message.id,
                "full_message": message.text
            }
            
            single_alert_queue.add_alert(self.user_id, alert_data)
            
            logger.info(f"Single Keyword alert triggered for user {self.user_id}: '{keyword}' in {group_identifier}")
            
        except Exception as e:
            logger.error(f"Error triggering single keyword alert: {str(e)}")
    
    def update_monitoring_settings(self, keywords, groups):
        self.monitored_keywords = [k.strip() for k in keywords if k.strip()]
        logger.info(f"Updated single monitoring settings for {self.user_id}: {len(self.monitored_keywords)} keywords - مراقبة شاملة لكامل الحساب")
    
    def run_coroutine(self, coro):
        if not self.loop:
            raise Exception("Single Event loop not initialized")
        
        future = asyncio.run_coroutine_threadsafe(coro, self.loop)
        return future.result(timeout=30)
    
    def stop(self):
        self.stop_flag.set()
        if self.thread:
            self.thread.join(timeout=5)

# مدير التليجرام الرئيسي للتطبيق المدمج
class SingleTelegramManager:
    def __init__(self):
        self.client_managers = {}
    
    def get_client_manager(self, user_id):
        if user_id not in self.client_managers:
            self.client_managers[user_id] = SingleTelegramClientManager(user_id)
        return self.client_managers[user_id]
    
    def setup_client(self, user_id, phone_number):
        try:
            if not SINGLE_API_ID or not SINGLE_API_HASH:
                socketio.emit('log_update', {
                    "message": "❌ لم يتم إعداد بيانات Telegram API"
                }, to=user_id)
                return {
                    "status": "error", 
                    "message": "❌ بيانات API غير متوفرة - يرجى إضافة TELEGRAM_API_ID و TELEGRAM_API_HASH في الأسرار"
                }
            
            socketio.emit('log_update', {
                "message": "🔄 جاري إعداد العميل..."
            }, to=user_id)
            
            client_manager = self.get_client_manager(user_id)
            client_manager.start_client_thread()
            
            socketio.emit('log_update', {
                "message": "📡 فحص حالة التصريح..."
            }, to=user_id)
            
            is_authorized = client_manager.run_coroutine(
                client_manager.client.is_user_authorized()
            )
            
            if not is_authorized:
                socketio.emit('log_update', {
                    "message": f"📱 إرسال كود التحقق إلى: {phone_number}"
                }, to=user_id)
                
                sent = client_manager.run_coroutine(
                    client_manager.client.send_code_request(phone_number)
                )
                
                with SINGLE_USERS_LOCK:
                    if user_id in SINGLE_USERS:
                        SINGLE_USERS[user_id]['awaiting_code'] = True
                        SINGLE_USERS[user_id]['phone_code_hash'] = sent.phone_code_hash
                        SINGLE_USERS[user_id]['client_manager'] = client_manager
                        SINGLE_USERS[user_id]['connected'] = True
                
                socketio.emit('login_status', {
                    "logged_in": False,
                    "connected": True,
                    "awaiting_code": True,
                    "awaiting_password": False,
                    "is_running": False
                }, to=user_id)
                
                socketio.emit('log_update', {
                    "message": "✅ تم إرسال كود التحقق - تحقق من رسائل تيليجرام"
                }, to=user_id)
                
                return {
                    "status": "code_required", 
                    "message": "📱 تم إرسال كود التحقق"
                }
            else:
                with SINGLE_USERS_LOCK:
                    if user_id in SINGLE_USERS:
                        SINGLE_USERS[user_id]['client_manager'] = client_manager
                        SINGLE_USERS[user_id]['connected'] = True
                        SINGLE_USERS[user_id]['authenticated'] = True
                        SINGLE_USERS[user_id]['awaiting_code'] = False
                        SINGLE_USERS[user_id]['awaiting_password'] = False
                
                socketio.emit('login_status', {
                    "logged_in": True,
                    "connected": True,
                    "awaiting_code": False,
                    "awaiting_password": False,
                    "is_running": False
                }, to=user_id)
                
                socketio.emit('connection_status', {
                    "status": "connected"
                }, to=user_id)
                
                return {"status": "success", "message": "✅ تم تسجيل الدخول"}
        
        except Exception as e:
            logger.error(f"Single Setup error for {user_id}: {str(e)}")
            socketio.emit('log_update', {
                "message": f"❌ خطأ في الإعداد: {str(e)}"
            }, to=user_id)
            return {"status": "error", "message": f"❌ خطأ: {str(e)}"}
    
    def verify_code(self, user_id, code):
        try:
            with SINGLE_USERS_LOCK:
                if user_id not in SINGLE_USERS or not SINGLE_USERS[user_id].get('awaiting_code'):
                    return {"status": "error", "message": "❌ لم يتم طلب كود التحقق"}
                
                client_manager = SINGLE_USERS[user_id].get('client_manager')
                phone_code_hash = SINGLE_USERS[user_id].get('phone_code_hash')
                phone = SINGLE_USERS[user_id]['settings']['phone']
            
            if not client_manager or not phone_code_hash:
                return {"status": "error", "message": "❌ بيانات الجلسة مفقودة"}
            
            try:
                user = client_manager.run_coroutine(
                    client_manager.client.sign_in(phone, code, phone_code_hash=phone_code_hash)
                )
                
                with SINGLE_USERS_LOCK:
                    SINGLE_USERS[user_id]['connected'] = True
                    SINGLE_USERS[user_id]['authenticated'] = True
                    SINGLE_USERS[user_id]['awaiting_code'] = False
                    SINGLE_USERS[user_id]['awaiting_password'] = False
                
                socketio.emit('login_status', {
                    "logged_in": True,
                    "connected": True,
                    "awaiting_code": False,
                    "awaiting_password": False,
                    "is_running": False
                }, to=user_id)
                
                socketio.emit('connection_status', {
                    "status": "connected"
                }, to=user_id)
                
                return {"status": "success", "message": "✅ تم التحقق بنجاح"}
            
            except SessionPasswordNeededError:
                with SINGLE_USERS_LOCK:
                    SINGLE_USERS[user_id]['awaiting_code'] = False
                    SINGLE_USERS[user_id]['awaiting_password'] = True
                
                socketio.emit('login_status', {
                    "logged_in": False,
                    "connected": True,
                    "awaiting_code": False,
                    "awaiting_password": True,
                    "is_running": False
                }, to=user_id)
                
                return {
                    "status": "password_required", 
                    "message": "🔒 يرجى إدخال كلمة مرور التحقق بخطوتين"
                }
        
        except PhoneCodeInvalidError:
            return {"status": "error", "message": "❌ كود التحقق غير صحيح"}
        except PhoneCodeExpiredError:
            return {"status": "error", "message": "❌ انتهت صلاحية كود التحقق"}
        except Exception as e:
            logger.error(f"Single Code verification error: {str(e)}")
            return {"status": "error", "message": f"❌ خطأ: {str(e)}"}
    
    def verify_password(self, user_id, password):
        try:
            with SINGLE_USERS_LOCK:
                if user_id not in SINGLE_USERS or not SINGLE_USERS[user_id].get('awaiting_password'):
                    return {"status": "error", "message": "❌ لم يتم طلب كلمة المرور"}
                
                client_manager = SINGLE_USERS[user_id].get('client_manager')
            
            if not client_manager:
                return {"status": "error", "message": "❌ بيانات الجلسة مفقودة"}
            
            try:
                await_result = client_manager.run_coroutine(
                    client_manager.client.sign_in(password=password)
                )
                
                with SINGLE_USERS_LOCK:
                    SINGLE_USERS[user_id]['connected'] = True
                    SINGLE_USERS[user_id]['authenticated'] = True
                    SINGLE_USERS[user_id]['awaiting_password'] = False
                
                return {"status": "success", "message": "✅ تم التحقق بنجاح"}
            
            except PasswordHashInvalidError:
                return {"status": "error", "message": "❌ كلمة المرور غير صحيحة"}
        
        except Exception as e:
            logger.error(f"Single Password verification error: {str(e)}")
            return {"status": "error", "message": f"❌ خطأ: {str(e)}"}
    
    def send_message_async(self, user_id, entity, message):
        try:
            with SINGLE_USERS_LOCK:
                if user_id not in SINGLE_USERS:
                    raise Exception("المستخدم غير موجود")
                
                client_manager = SINGLE_USERS[user_id].get('client_manager')
            
            if not client_manager:
                raise Exception("العميل غير متصل")
            
            is_authorized = client_manager.run_coroutine(
                client_manager.client.is_user_authorized()
            )
            
            if not is_authorized:
                raise Exception("العميل غير مصرح")
            
            try:
                entity_obj = client_manager.run_coroutine(
                    client_manager.client.get_entity(entity)
                )
            except:
                if not entity.startswith('@') and not entity.startswith('https://'):
                    entity = '@' + entity
                entity_obj = client_manager.run_coroutine(
                    client_manager.client.get_entity(entity)
                )
            
            result = client_manager.run_coroutine(
                client_manager.client.send_message(entity_obj, message)
            )
            
            return {"success": True, "message_id": result.id}
        
        except Exception as e:
            logger.error(f"Single Send message error: {str(e)}")
            raise Exception(str(e))

single_telegram_manager = SingleTelegramManager()

# نظام المراقبة المحسن للتطبيق المدمج
def single_monitoring_worker(user_id):
    logger.info(f"Starting single enhanced monitoring worker with event handlers for user {user_id}")
    
    try:
        with SINGLE_USERS_LOCK:
            if user_id in SINGLE_USERS:
                SINGLE_USERS[user_id]['monitoring_active'] = True
                client_manager = SINGLE_USERS[user_id].get('client_manager')
                settings = SINGLE_USERS[user_id]['settings']
        
        if not client_manager:
            logger.error(f"No single client manager for user {user_id}")
            return
        
        watch_words = settings.get('watch_words', [])
        send_groups = settings.get('groups', [])
        
        if hasattr(client_manager, 'update_monitoring_settings'):
            client_manager.update_monitoring_settings(watch_words, send_groups)
        
        if watch_words:
            socketio.emit('log_update', {
                "message": f"🚀 بدأت المراقبة الشاملة الفورية - {len(watch_words)} كلمة مراقبة في كامل الحساب | الإرسال لـ {len(send_groups)} مجموعة"
            }, to=user_id)
        else:
            socketio.emit('log_update', {
                "message": f"🚀 بدأت المراقبة الشاملة لكامل الرسائل في الحساب | الإرسال لـ {len(send_groups)} مجموعة"
            }, to=user_id)
        
        consecutive_errors = 0
        max_consecutive_errors = 5
        
        while True:
            with SINGLE_USERS_LOCK:
                if user_id not in SINGLE_USERS or not SINGLE_USERS[user_id]['is_running']:
                    logger.info(f"Stopping single monitoring for user {user_id}")
                    break
                
                user_data = SINGLE_USERS[user_id].copy()
                SINGLE_USERS[user_id]['monitoring_active'] = True
            
            try:
                settings = user_data['settings']
                send_type = settings.get('send_type', 'manual')
                current_time = time.time()
                
                if send_type == 'scheduled':
                    interval_seconds = int(settings.get('interval_seconds', 3600))
                    last_send = user_data.get('last_scheduled_send', 0)
                    
                    if current_time - last_send >= interval_seconds:
                        logger.info(f"Executing single scheduled send for user {user_id}")
                        single_execute_scheduled_messages(user_id, settings)
                        
                        with SINGLE_USERS_LOCK:
                            if user_id in SINGLE_USERS:
                                SINGLE_USERS[user_id]['last_scheduled_send'] = current_time
                
                consecutive_errors = 0
                
                status_info = {
                    'timestamp': time.strftime('%H:%M:%S'),
                    'status': 'active',
                    'type': 'event_driven_monitoring',
                    'keywords_active': bool(watch_words),
                    'event_handlers': True
                }
                
                socketio.emit('heartbeat', status_info, to=user_id)
            
            except Exception as e:
                consecutive_errors += 1
                logger.error(f"Single Monitoring cycle error for {user_id}: {str(e)}")
                
                socketio.emit('log_update', {
                    "message": f"⚠️ خطأ في المراقبة: {str(e)[:100]}"
                }, to=user_id)
                
                if consecutive_errors >= max_consecutive_errors:
                    socketio.emit('log_update', {
                        "message": f"❌ تم إيقاف المراقبة بسبب تكرار الأخطاء ({consecutive_errors})"
                    }, to=user_id)
                    break
            
            time.sleep(10)
    
    except Exception as e:
        logger.error(f"Single Monitoring worker error for {user_id}: {str(e)}")
    finally:
        with SINGLE_USERS_LOCK:
            if user_id in SINGLE_USERS:
                SINGLE_USERS[user_id]['is_running'] = False
                SINGLE_USERS[user_id]['monitoring_active'] = False
                SINGLE_USERS[user_id]['thread'] = None
        
        socketio.emit('log_update', {
            "message": "⏹ تم إيقاف نظام المراقبة المحسن"
        }, to=user_id)
        
        socketio.emit('heartbeat', {
            'timestamp': time.strftime('%H:%M:%S'),
            'status': 'stopped'
        }, to=user_id)
        
        logger.info(f"Single Enhanced monitoring worker ended for user {user_id}")

def single_execute_scheduled_messages(user_id, settings):
    groups = settings.get('groups', [])
    message = settings.get('message', '')
    
    if not groups or not message:
        return
    
    try:
        socketio.emit('log_update', {
            "message": f"📅 تنفيذ الإرسال المجدول إلى {len(groups)} مجموعة"
        }, to=user_id)
        
        successful = 0
        failed = 0
        
        for i, group in enumerate(groups, 1):
            try:
                result = single_telegram_manager.send_message_async(user_id, group, message)
                
                socketio.emit('log_update', {
                    "message": f"✅ [{i}/{len(groups)}] إرسال مجدول نجح إلى: {group}"
                }, to=user_id)
                
                successful += 1
                with SINGLE_USERS_LOCK:
                    if user_id in SINGLE_USERS:
                        SINGLE_USERS[user_id]['stats']['sent'] += 1
                
                if i < len(groups):
                    time.sleep(3)
            
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Single Scheduled send error to {group}: {error_msg}")
                
                socketio.emit('log_update', {
                    "message": f"❌ [{i}/{len(groups)}] إرسال مجدول فشل إلى {group}"
                }, to=user_id)
                
                failed += 1
                with SINGLE_USERS_LOCK:
                    if user_id in SINGLE_USERS:
                        SINGLE_USERS[user_id]['stats']['errors'] += 1
        
        socketio.emit('log_update', {
            "message": f"📊 انتهى الإرسال المجدول: ✅ {successful} نجح | ❌ {failed} فشل"
        }, to=user_id)
        
    except Exception as e:
        logger.error(f"Single Scheduled messages error: {str(e)}")

# أحداث Socket.IO للتطبيق المدمج
@socketio.on('connect')
def single_handle_connect():
    if 'single_user_id' in session:
        user_id = session['single_user_id']
        join_room(user_id)
        logger.info(f"Single User {user_id} connected via socket")
        
        with SINGLE_USERS_LOCK:
            if user_id in SINGLE_USERS:
                connected = SINGLE_USERS[user_id].get('connected', False)
                authenticated = SINGLE_USERS[user_id].get('authenticated', False)
                awaiting_code = SINGLE_USERS[user_id].get('awaiting_code', False)
                awaiting_password = SINGLE_USERS[user_id].get('awaiting_password', False)
                is_running = SINGLE_USERS[user_id].get('is_running', False)
                
                emit('connection_status', {
                    "status": "connected" if connected else "disconnected"
                })
                
                emit('login_status', {
                    "logged_in": authenticated,
                    "connected": connected,
                    "awaiting_code": awaiting_code,
                    "awaiting_password": awaiting_password,
                    "is_running": is_running
                })
        
        emit('console_log', {
            "message": f"[{time.strftime('%H:%M:%S')}] INFO: Single Socket connected"
        })
        
        emit('log_update', {
            "message": f"🔄 تم الاتصال بالخادم المدمج - {time.strftime('%H:%M:%S')}"
        })

@socketio.on('disconnect')
def single_handle_disconnect():
    if 'single_user_id' in session:
        user_id = session['single_user_id']
        leave_room(user_id)
        logger.info(f"Single User {user_id} disconnected from socket")

# المسارات الأساسية للتطبيق المدمج
@app.route("/single")
def single_index():
    if 'single_user_id' not in session:
        session['single_user_id'] = str(uuid.uuid4())
        session.permanent = True
    
    user_id = session['single_user_id']
    settings = single_load_settings(user_id)
    connection_status = "disconnected"
    
    with SINGLE_USERS_LOCK:
        if user_id in SINGLE_USERS:
            connected = SINGLE_USERS[user_id].get('connected', False)
            connection_status = "connected" if connected else "disconnected"
    
    return render_template_string(INDEX_HTML,
                          settings=settings,
                          connection_status=connection_status)

# API Routes للتطبيق المدمج
@app.route("/single/api/save_login", methods=["POST"])
def single_api_save_login():
    user_id = session['single_user_id']
    data = request.json
    
    if not data or not data.get('phone'):
        return jsonify({
            "success": False, 
            "message": "❌ يرجى إدخال رقم الهاتف"
        })
    
    settings = {
        'phone': data.get('phone'),
        'password': data.get('password', ''),
        'login_time': time.time()
    }
    
    if not single_save_settings(user_id, settings):
        return jsonify({
            "success": False, 
            "message": "❌ فشل في حفظ البيانات"
        })
    
    try:
        socketio.emit('log_update', {
            "message": "🔄 بدء عملية تسجيل الدخول..."
        }, to=user_id)
        
        with SINGLE_USERS_LOCK:
            SINGLE_USERS[user_id] = {
                'client_manager': None,
                'settings': settings,
                'thread': None,
                'is_running': False,
                'stats': {"sent": 0, "errors": 0},
                'connected': False,
                'authenticated': False,
                'awaiting_code': False,
                'awaiting_password': False,
                'phone_code_hash': None,
                'monitoring_active': False,
                'event_handlers_registered': False
            }
        
        result = single_telegram_manager.setup_client(user_id, settings['phone'])
        
        if result["status"] == "success":
            socketio.emit('log_update', {
                "message": "✅ تم تسجيل الدخول بنجاح"
            }, to=user_id)
            
            socketio.emit('connection_status', {
                "status": "connected"
            }, to=user_id)
            
            return jsonify({
                "success": True, 
                "message": "✅ تم تسجيل الدخول"
            })
        
        elif result["status"] == "code_required":
            socketio.emit('log_update', {
                "message": "📱 تم إرسال كود التحقق"
            }, to=user_id)
            
            return jsonify({
                "success": True, 
                "message": "📱 تم إرسال كود التحقق", 
                "code_required": True
            })
        
        else:
            error_message = result.get('message', 'خطأ غير معروف')
            socketio.emit('log_update', {
                "message": f"❌ {error_message}"
            }, to=user_id)
            
            return jsonify({
                "success": False, 
                "message": f"❌ {error_message}"
            })
    
    except Exception as e:
        logger.error(f"Single Login error for user {user_id}: {str(e)}")
        socketio.emit('log_update', {
            "message": f"❌ خطأ: {str(e)}"
        }, to=user_id)
        
        return jsonify({
            "success": False, 
            "message": f"❌ خطأ: {str(e)}"
        })

@app.route("/single/api/verify_code", methods=["POST"])
def single_api_verify_code():
    user_id = session['single_user_id']
    data = request.json
    
    if not data:
        return jsonify({
            "success": False, 
            "message": "❌ لم يتم إرسال البيانات"
        })
    
    code = data.get('code')
    password = data.get('password')
    
    if not code and not password:
        return jsonify({
            "success": False, 
            "message": "❌ يرجى إدخال الكود أو كلمة المرور"
        })
    
    try:
        if code:
            result = single_telegram_manager.verify_code(user_id, code)
        else:
            result = single_telegram_manager.verify_password(user_id, password)
        
        if result["status"] == "success":
            socketio.emit('log_update', {
                "message": "✅ تم التحقق بنجاح"
            }, to=user_id)
            
            socketio.emit('connection_status', {
                "status": "connected"
            }, to=user_id)
            
            return jsonify({
                "success": True, 
                "message": "✅ تم التحقق بنجاح"
            })
        
        elif result["status"] == "password_required":
            return jsonify({
                "success": True, 
                "message": result["message"], 
                "password_required": True
            })
        
        else:
            error_message = result.get('message', 'فشل التحقق')
            socketio.emit('log_update', {
                "message": f"❌ {error_message}"
            }, to=user_id)
            
            return jsonify({
                "success": False, 
                "message": f"❌ {error_message}"
            })
    
    except Exception as e:
        socketio.emit('log_update', {
            "message": f"❌ خطأ في التحقق: {str(e)}"
        }, to=user_id)
        
        return jsonify({
            "success": False, 
            "message": f"❌ خطأ: {str(e)}"
        })

@app.route("/single/api/save_settings", methods=["POST"])
def single_api_save_settings():
    user_id = session['single_user_id']
    data = request.json
    
    if not data:
        return jsonify({
            "success": False, 
            "message": "❌ لم يتم إرسال البيانات"
        })
    
    current_settings = single_load_settings(user_id)
    current_settings.update({
        'message': data.get('message', ''),
        'groups': [g.strip() for g in data.get('groups', '').split('\n') if g.strip()],
        'interval_seconds': int(data.get('interval_seconds', 3600)),
        'watch_words': [w.strip() for w in data.get('watch_words', '').split('\n') if w.strip()],
        'send_type': data.get('send_type', 'manual'),
        'max_retries': int(data.get('max_retries', 5)),
        'auto_reconnect': data.get('auto_reconnect', False)
    })
    
    if single_save_settings(user_id, current_settings):
        with SINGLE_USERS_LOCK:
            if user_id in SINGLE_USERS:
                SINGLE_USERS[user_id]['settings'] = current_settings
                client_manager = SINGLE_USERS[user_id].get('client_manager')
                if client_manager and hasattr(client_manager, 'update_monitoring_settings'):
                    client_manager.update_monitoring_settings(
                        current_settings.get('watch_words', []),
                        current_settings.get('groups', [])
                    )
        
        socketio.emit('log_update', {
            "message": "✅ تم حفظ الإعدادات بنجاح"
        }, to=user_id)
        
        return jsonify({
            "success": True, 
            "message": "✅ تم حفظ الإعدادات"
        })
    else:
        return jsonify({
            "success": False, 
            "message": "❌ فشل في حفظ الإعدادات"
        })

@app.route("/single/api/start_monitoring", methods=["POST"])
def single_api_start_monitoring():
    user_id = session['single_user_id']
    
    with SINGLE_USERS_LOCK:
        if user_id not in SINGLE_USERS:
            return jsonify({
                "success": False, 
                "message": "❌ لم يتم إعداد الحساب"
            })
        
        if not SINGLE_USERS[user_id].get('authenticated'):
            return jsonify({
                "success": False, 
                "message": "❌ يجب تسجيل الدخول أولاً"
            })
        
        if SINGLE_USERS[user_id]['is_running']:
            return jsonify({
                "success": False, 
                "message": "✅ النظام يعمل بالفعل"
            })
        
        SINGLE_USERS[user_id]['is_running'] = True
    
    socketio.emit('log_update', {
        "message": "🚀 بدء تشغيل نظام المراقبة المحسن مع Event Handlers..."
    }, to=user_id)
    
    try:
        monitoring_thread = threading.Thread(
            target=single_monitoring_worker, 
            args=(user_id,), 
            daemon=True
        )
        monitoring_thread.start()
        
        with SINGLE_USERS_LOCK:
            SINGLE_USERS[user_id]['thread'] = monitoring_thread
        
        return jsonify({
            "success": True, 
            "message": "🚀 بدأت المراقبة المحسنة مع Event Handlers"
        })
    
    except Exception as e:
        logger.error(f"Failed to start single monitoring for {user_id}: {str(e)}")
        
        with SINGLE_USERS_LOCK:
            SINGLE_USERS[user_id]['is_running'] = False
        
        return jsonify({
            "success": False, 
            "message": f"❌ فشل في بدء المراقبة: {str(e)}"
        })

@app.route("/single/api/stop_monitoring", methods=["POST"])
def single_api_stop_monitoring():
    user_id = session['single_user_id']
    
    with SINGLE_USERS_LOCK:
        if user_id in SINGLE_USERS and SINGLE_USERS[user_id]['is_running']:
            SINGLE_USERS[user_id]['is_running'] = False
            socketio.emit('log_update', {
                "message": "⏹ إيقاف نظام المراقبة..."
            }, to=user_id)
            
            return jsonify({
                "success": True, 
                "message": "⏹ تم إيقاف المراقبة"
            })
    
    return jsonify({
        "success": False, 
        "message": "❌ النظام غير مشغل"
    })

@app.route("/single/api/send_now", methods=["POST"])
def single_api_send_now():
    user_id = session['single_user_id']
    
    with SINGLE_USERS_LOCK:
        if user_id not in SINGLE_USERS:
            return jsonify({
                "success": False, 
                "message": "❌ لم يتم إعداد الحساب"
            })
        
        if not SINGLE_USERS[user_id].get('authenticated'):
            return jsonify({
                "success": False, 
                "message": "❌ يجب تسجيل الدخول أولاً"
            })
        
        settings = SINGLE_USERS[user_id]['settings']
    
    groups = settings.get('groups', [])
    message = settings.get('message', '')
    
    if not groups or not message:
        return jsonify({
            "success": False, 
            "message": "❌ يرجى تحديد المجموعات والرسالة"
        })
    
    socketio.emit('log_update', {
        "message": f"🚀 بدء الإرسال الفوري إلى {len(groups)} مجموعة"
    }, to=user_id)
    
    def send_messages():
        try:
            successful = 0
            failed = 0
            
            for i, group in enumerate(groups, 1):
                try:
                    result = single_telegram_manager.send_message_async(user_id, group, message)
                    
                    socketio.emit('log_update', {
                        "message": f"✅ [{i}/{len(groups)}] نجح إلى: {group}"
                    }, to=user_id)
                    
                    successful += 1
                    with SINGLE_USERS_LOCK:
                        if user_id in SINGLE_USERS:
                            SINGLE_USERS[user_id]['stats']['sent'] += 1
                    
                    socketio.emit('stats_update', SINGLE_USERS[user_id]['stats'], to=user_id)
                    
                    if i < len(groups):
                        time.sleep(3)
                
                except Exception as e:
                    error_msg = str(e)
                    if "banned" in error_msg.lower():
                        error_type = "محظور"
                    elif "private" in error_msg.lower():
                        error_type = "خاص/محدود"
                    elif "can't write" in error_msg.lower():
                        error_type = "غير مسموح"
                    else:
                        error_type = "خطأ"
                    
                    logger.error(f"Single Send error to {group}: {error_msg}")
                    socketio.emit('log_update', {
                        "message": f"❌ [{i}/{len(groups)}] فشل إلى {group}: {error_type}"
                    }, to=user_id)
                    
                    failed += 1
                    with SINGLE_USERS_LOCK:
                        if user_id in SINGLE_USERS:
                            SINGLE_USERS[user_id]['stats']['errors'] += 1
                    
                    socketio.emit('stats_update', SINGLE_USERS[user_id]['stats'], to=user_id)
            
            socketio.emit('log_update', {
                "message": f"📊 انتهى الإرسال الفوري: ✅ {successful} نجح | ❌ {failed} فشل"
            }, to=user_id)
        
        except Exception as e:
            logger.error(f"Single Send thread error: {str(e)}")
    
    threading.Thread(target=send_messages, daemon=True).start()
    
    return jsonify({
        "success": True, 
        "message": f"🚀 بدأ إرسال {len(groups)} رسالة"
    })

@app.route("/single/api/get_stats", methods=["GET"])
def single_api_get_stats():
    user_id = session.get('single_user_id')
    if not user_id:
        return jsonify({"sent": 0, "errors": 0})
    
    with SINGLE_USERS_LOCK:
        if user_id in SINGLE_USERS:
            return jsonify(SINGLE_USERS[user_id]['stats'])
    
    return jsonify({"sent": 0, "errors": 0})

@app.route("/single/api/get_login_status", methods=["GET"])
def single_api_get_login_status():
    user_id = session.get('single_user_id')
    if not user_id:
        return jsonify({"logged_in": False, "connected": False})
    
    with SINGLE_USERS_LOCK:
        if user_id in SINGLE_USERS:
            return jsonify({
                "logged_in": SINGLE_USERS[user_id].get('authenticated', False), 
                "connected": SINGLE_USERS[user_id].get('connected', False),
                "is_running": SINGLE_USERS[user_id].get('is_running', False)
            })
    
    return jsonify({"logged_in": False, "connected": False, "is_running": False})

@app.route("/single/api/reset_login", methods=["POST"])
def single_api_reset_login():
    user_id = session['single_user_id']
    
    with SINGLE_USERS_LOCK:
        if user_id in SINGLE_USERS:
            if SINGLE_USERS[user_id]['is_running']:
                SINGLE_USERS[user_id]['is_running'] = False
            
            client_manager = SINGLE_USERS[user_id].get('client_manager')
            if client_manager:
                client_manager.stop()
            
            del SINGLE_USERS[user_id]
    
    session_file = os.path.join(SINGLE_SESSIONS_DIR, f"{user_id}_session.session")
    if os.path.exists(session_file):
        try:
            os.remove(session_file)
        except Exception as e:
            logger.error(f"Failed to remove single session file: {str(e)}")
    
    socketio.emit('log_update', {
        "message": "🔄 إعادة تعيين جلسة تسجيل الدخول"
    }, to=user_id)
    
    socketio.emit('connection_status', {
        "status": "disconnected"
    }, to=user_id)
    
    return jsonify({
        "success": True, 
        "message": "✅ تم إعادة التعيين"
    })

@app.route("/single/api/logout", methods=["POST"])
def single_api_logout():
    user_id = session['single_user_id']
    
    with SINGLE_USERS_LOCK:
        if user_id in SINGLE_USERS:
            if SINGLE_USERS[user_id]['is_running']:
                SINGLE_USERS[user_id]['is_running'] = False
            
            client_manager = SINGLE_USERS[user_id].get('client_manager')
            if client_manager:
                try:
                    client_manager.run_coroutine(client_manager.client.log_out())
                except:
                    pass
                client_manager.stop()
            
            del SINGLE_USERS[user_id]
    
    session_file = os.path.join(SINGLE_SESSIONS_DIR, f"{user_id}_session.session")
    settings_file = os.path.join(SINGLE_SESSIONS_DIR, f"{user_id}.json")
    
    for file_path in [session_file, settings_file]:
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception as e:
                logger.error(f"Failed to remove single file {file_path}: {str(e)}")
    
    return jsonify({
        "success": True, 
        "message": "✅ تم تسجيل الخروج"
    })

# بدء نظام التنبيهات عند تشغيل التطبيق المدمج
single_alert_queue.start()

# تحميل الجلسات عند بدء التطبيق المدمج
single_load_all_sessions()

if __name__ == "__main__":
    print("🚀 تشغيل التطبيق المدمج لمراقبة التليجرام...")
    print("🔗 الرابط: http://0.0.0.0:6000/single")
    
    # إنشاء مجلد الجلسات إذا لم يكن موجوداً
    os.makedirs(SINGLE_SESSIONS_DIR, exist_ok=True)
    
    try:
        socketio.run(
            app, 
            host="0.0.0.0", 
            port=6000, 
            debug=False,
            use_reloader=False,
            allow_unsafe_werkzeug=True
        )
    except Exception as e:
        logger.error(f"خطأ في تشغيل التطبيق المدمج: {str(e)}")
        print(f"❌ خطأ: {str(e)}")
        print("جرب تغيير المنفذ إلى 6001 أو 6002")
