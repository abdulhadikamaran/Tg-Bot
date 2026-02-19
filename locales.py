
"""
Localization text resources for VexBot.
Supports: Kurdish Sorani ('ku'), English ('en').
"""

STRINGS = {
    "ku": {
        # Buttons
        "btn_optin": "✨ ئاگاداریەکان چالاک بکە ✨",
        "btn_add_to_group": "➕ زیادکردن بۆ گرووپ",
        "btn_perm_admin": "🔒 تەنها ئەدمین (گۆڕین)",
        "btn_perm_all": "🔓 هەمووان (گۆڕین)",
        "btn_lang_ku": "🏳️ گۆڕینی زمان: کوردی",
        "btn_lang_en": "🇺🇸 Change Language: English",

        # Welcome / Setup
        "welcome_group_title": "✨ <b>بەخێربێیت بۆ گرووپ!</b> ✨",
        "welcome_group_text": "📣 دوگمەکە دابگرە بۆ وەرگرتنی\nئاگاداریە گرنگەکان 👇",
        
        "admin_promoted": (
            "✅ <b>سڵاو! من ئێستا ئەدمینم.</b>\n\n"
            "🚀 <b>دەست دەکەم بە ڕێکخستنی گرووپ...</b>"
        ),
        
        "need_admin": (
            "👋 <b>سڵاو، سوپاس بۆ زیادکردنم بۆ {chat_title}!</b>\n\n"
            "❗️ <b>بۆ ئەوەی کار بکەم، پێویستە بمکەیت بە ئەدمین.</b>\n\n"
            "🔑 <b>تکایە ئەم کارانە بکە:</b>\n"
            "1️⃣ کلیک لە ناوی گرووپ بکە.\n"
            "2️⃣ بڕۆ بۆ بەشی 'Edit' و دواتر 'Administrators'.\n"
            "3️⃣ 'Add Admin' دابگرە و بۆتەکە هەڵبژێرە.\n\n"
            "⚡ <i>دوای ئەوەی بووم بە ئەدمین، خۆم باقی کارەکان دەکەم!</i>"
        ),

        # Errors
        "error_admin_only": (
            "<b>⛔ تەنها ئەدمین</b>\n\n"
            "تکایە داوا لە ئەدمین بکە."
        ),
        "error_cooldown": (
            "⏳ <b>هێواش بە گوڵەکەم!</b>\n"
            "ناتوانیت هەموو ئەندامان تاگ بکەیت بۆ ماوەی <b>{minutes} خولەک</b>."
        ),
        "error_group_only": (
            "🚫 <b>ئەم فەرمانە تەنها لە گرووپ کار دەکات.</b>\n\n"
            "تکایە بۆتەکە زیاد بکە بۆ گرووپێک سەرەتا."
        ),
        "error_no_members": (
            "📭 <b>هیچ ئەندامێک تۆمار نەکراوە!</b>\n\n"
            "💬 ئەندامەکان پێویستە نامە بنێرن\n"
            "✨ یان دوگمەی تۆمارکردن دابگرن"
        ),

        # Start (Private)
        "start_private": (
            "👋 <b>بەخێربێیت بۆ بۆتی ئاگادارکردنەوە!</b>\n\n"
            "🤖 <b>ئەم بۆتە چی دەکات؟</b>\n"
            "ئەم بۆتە یارمەتیت دەدات هەموو ئەندامانی گرووپەکەت بانگ بکەیت بە یەک جار!\n"
            "بێ ئەوەی ناوی یەک بە یەکیان بنووسیت.\n\n"
            "✨ <b>تایبەتمەندیەکان:</b>\n"
            "🔹 بانگکردنی هەمووان بە /everyone\n"
            "🔹 دیاریکردنی دەسەڵات (تەنها ئەدمین یان هەمووان)\n"
            "🔹 خێرا و سەلامەت\n"
            "🔹 پشتگیری کوردی سۆرانی و ئینگلیزی\n\n"
            "🚀 <b>چۆن بەکاری بهێنم؟</b>\n"
            "1️⃣ بۆتەکە زیاد بکە بۆ گرووپەکەت\n"
            "2️⃣ بیکە بە ئەدمین (Admin)\n"
            "3️⃣ بنووسە /everyone لە گرووپ!\n\n"
            "👇 <b>کلیک لە خوارەوە بکە بۆ زیادکردن:</b>"
        ),

        # Help
        "help_text": (
            "📣 <b>لیستی فەرمانەکان</b>\n\n"
            "1️⃣ <b>بانگکردنی هەمووان</b>\n"
            "/everyone\n\n"
            "2️⃣ <b>ئاماری گرووپ</b>\n"
            "/stats\n\n"
            "3️⃣ <b>ڕێکخستنی مۆڵەت و زمان</b>\n"
            "/settings\n\n"
            "4️⃣ <b>دووبارە ناردنی دوگمەی تۆمارکردن</b>\n"
            "/setup\n\n"
            "5️⃣ <b>لیستی ئەندامە تۆمارکراوەکان</b>\n"
            "/members\n\n"
            "6️⃣ <b>یارمەتی</b>\n"
            "/help\n"
        ),

        # Stats
        "stats_header": "📊 <b>ئاماری گرووپ: {chat_title}</b>",
        "stats_total": "👥 <b>کۆی گشتی:</b> {total}",
        "stats_active": "🔥 <b>چالاك:</b> {active} (100%)",
        "stats_inactive": "💤 <b>ناچالاك:</b> {inactive}",
        "stats_health": "📈 <b>تەندروستی گرووپ:</b>",
        "stats_perm_admin": "🔒 <b>مۆڵەتی @everyone:</b> ئەدمین",
        "stats_perm_all": "🔓 <b>مۆڵەتی @everyone:</b> هەمووان",

        # Settings
        "settings_text": "⚙️ <b>ڕێکخستنەکان</b>\n\n{status_text}\n{lang_text}\n\n👇 دەستکاری بکە:",
        "settings_perm_admin": "🔒 <b>مۆڵەت:</b> تەنها ئەدمین",
        "settings_perm_all": "🔓 <b>مۆڵەت:</b> هەموو ئەندامەکان",
        "settings_lang_ku": "🏳️ <b>زمان:</b> کوردی",
        "settings_lang_en": "🇺🇸 <b>زمان:</b> English",
        "settings_alert_admin": "⛔ تەنها ئەدمین دەتوانێت دەستکاری بکات!",
        "settings_updated": "✅ ڕێکخستنەکان گۆڕدران",

        # Opt-in
        "optin_success": "✅ چالاک کرا!\n\nلە ئێستاوە ئاگاداریەکانی گرووپ وەردەگریت ✨",
        "optin_already": "ℹ️ تۆ پێشتر تۆمارکراویت!",

        # Everyone
        "everyone_sent": "✅ ئاگاداری بۆ <b>{count}</b> ئەندام نێردرا",
        
        # Members
        "members_header": "👥 <b>ئەندامە تۆمارکراوەکان:</b> ({count})\n\n",
    },

    "en": {
        # Buttons
        "btn_optin": "✨ Enable Notifications ✨",
        "btn_add_to_group": "➕ Add to Group",
        "btn_perm_admin": "🔒 Admin Only (Change)",
        "btn_perm_all": "🔓 Everyone (Change)",
        "btn_lang_ku": "🏳️ Change Language: Kurdish",
        "btn_lang_en": "🇺🇸 Change Language: English",

        # Welcome / Setup
        "welcome_group_title": "✨ <b>Welcome to the Group!</b> ✨",
        "welcome_group_text": "📣 Tap the button below to receive\nimportant mentions & updates 👇",
        
        "admin_promoted": (
            "✅ <b>Hello! I am now an admin.</b>\n\n"
            "🚀 <b>Starting group setup...</b>"
        ),
        
        "need_admin": (
            "👋 <b>Hi, thanks for adding me to {chat_title}!</b>\n\n"
            "❗️ <b>To function correctly, I need Admin permissions.</b>\n\n"
            "🔑 <b>Please follow these steps:</b>\n"
            "1️⃣ Tap the group name.\n"
            "2️⃣ Go to 'Edit' then 'Administrators'.\n"
            "3️⃣ Tap 'Add Admin' and select this bot.\n\n"
            "⚡ <i>Once I'm admin, I'll handle the rest!</i>"
        ),

        # Errors
        "error_admin_only": (
            "<b>⛔ Admins Only</b>\n\n"
            "Please ask an admin."
        ),
        "error_cooldown": (
            "⏳ <b>Slow down!</b>\n"
            "You can execute this command again in <b>{minutes} minutes</b>."
        ),
        "error_group_only": (
            "🚫 <b>This command only works in groups.</b>\n\n"
            "Please add the bot to a group first."
        ),
        "error_no_members": (
            "📭 <b>No members tracked yet!</b>\n\n"
            "💬 Members need to send a message\n"
            "✨ Or tap the Opt-in button."
        ),

        # Start (Private)
        "start_private": (
            "👋 <b>Welcome to VexBot!</b>\n\n"
            "🤖 <b>What does this bot do?</b>\n"
            "It helps you verify and mention all group members at once!\n"
            "Without manually typing usernames.\n\n"
            "✨ <b>Features:</b>\n"
            "🔹 Mention everyone with /everyone\n"
            "🔹 Permission control (Admin only / Everyone)\n"
            "🔹 Fast & Safe\n"
            "🔹 Supports Kurdish & English\n\n"
            "🚀 <b>How to use?</b>\n"
            "1️⃣ Add bot to your group\n"
            "2️⃣ Promote to Admin\n"
            "3️⃣ Type /everyone in the group!\n\n"
            "👇 <b>Click below to add:</b>"
        ),

        # Help
        "help_text": (
            "📣 <b>Command List</b>\n\n"
            "1️⃣ <b>Mention Everyone</b>\n"
            "/everyone\n\n"
            "2️⃣ <b>Group Statistics</b>\n"
            "/stats\n\n"
            "3️⃣ <b>Settings (Language & Perms)</b>\n"
            "/settings\n\n"
            "4️⃣ <b>Resend Opt-in Button</b>\n"
            "/setup\n\n"
            "5️⃣ <b>List Tracked Members</b>\n"
            "/members\n\n"
            "6️⃣ <b>Help</b>\n"
            "/help\n"
        ),

        # Stats
        "stats_header": "📊 <b>Group Stats: {chat_title}</b>",
        "stats_total": "👥 <b>Total Members:</b> {total}",
        "stats_active": "🔥 <b>Active:</b> {active} (100%)",
        "stats_inactive": "💤 <b>Inactive:</b> {inactive}",
        "stats_health": "📈 <b>Group Health:</b>",
        "stats_perm_admin": "🔒 <b>Permission:</b> Admin Only",
        "stats_perm_all": "🔓 <b>Permission:</b> Everyone",

        # Settings
        "settings_text": "⚙️ <b>Settings</b>\n\n{status_text}\n{lang_text}\n\n👇 Tap to change:",
        "settings_perm_admin": "🔒 <b>Permission:</b> Admin Only",
        "settings_perm_all": "🔓 <b>Permission:</b> Everyone",
        "settings_lang_ku": "🏳️ <b>Language:</b> Kurdish",
        "settings_lang_en": "🇺🇸 <b>Language:</b> English",
        "settings_alert_admin": "⛔ Only admins can change settings!",
        "settings_updated": "✅ Settings updated",

        # Opt-in
        "optin_success": "✅ Activated!\n\nYou will now receive group mentions ✨",
        "optin_already": "ℹ️ You are already on the list!",

        # Everyone
        "everyone_sent": "✅ Notification sent to <b>{count}</b> members",
        
        # Members
        "members_header": "👥 <b>Tracked Members:</b> ({count})\n\n",
    }
}

def get_string(lang: str, key: str, **kwargs) -> str:
    """Retrieve and format a string for the given language."""
    # Default to English if lang not found
    lang_dict = STRINGS.get(lang, STRINGS["en"])
    # Default to key if not found in dict
    text = lang_dict.get(key, key)
    
    if kwargs:
        return text.format(**kwargs)
    return text
