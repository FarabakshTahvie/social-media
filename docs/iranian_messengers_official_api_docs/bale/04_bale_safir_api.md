# سامانه ارسال پیام در بله (سفیر)

سرویس سفیر، سرویس ارسال پیام در بازوهای بله است که به صورت RESTFUL پیاده‌سازی شده
است. با استفاده از این سرویس میتوانید انواع مختلفی از پیامها را برای کاربران موردنظر خود ارسال
کنید. برای استفاده api های این سرویس، لازم است Api Access Key سازمان خود را در هر فراخوانی
API از سرویس ارسال کنید.

## سرویس ارسال پیام [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%B1%D9%88%DB%8C%D8%B3-%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85)

از این سرویس به منظور ارسال پیام به شماره تماس مشخص شده استفاده می شود:

### آدرس سرویس ارسال پیام [Permalink for this section](https://docs.bale.ai/safir\#%D8%A2%D8%AF%D8%B1%D8%B3-%D8%B3%D8%B1%D9%88%DB%8C%D8%B3-%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85)

```

Protocol: https
Method: POST
Type: JSON
Url: https://safir.bale.ai/api/v3/send_message
```

* * *

### ساختار ورودی ارسال پیام [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-%D9%88%D8%B1%D9%88%D8%AF%DB%8C-%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85)

| فیلد | نوع | اجباری | توضیح |
| --- | --- | --- | --- |
| api-access-key (Header) | String | بله | برای احراز هویت لازم است این فیلد را مقداردهی کنید. `Key Access Api` سازمان پس از ساخت سفیر در [پنل کسب و کار بله](https://business.bale.ai/) در اختیار شما قرار می‌گیرد. |
| request\_id (Body) | String | خیر | این فیلد به منظور تضمین عدم ارسال پیام تکراری در صورت تکرار درخواست استفاده می‌شود. [توضیحات](https://docs.bale.ai/safir#idempotency-section) |
| bot\_id (Body) | Integer | بله | شناسه عددی بازویی که می‌خواهید با آن پیامتان را ارسال کنید. |
| phone\_number (Body) | String | بله | شماره تلفن مقصد (باید با 98 شروع شود و بدون کاراکتر اضافه) |
| message\_data (Body) | Object of MessageData | بله | اطلاعات پیام مورد نظر برای ارسال |

* * *

#### ساختار `MessageData` [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-messagedata)

| فیلد | نوع | اجباری | توضیح |
| --- | --- | --- | --- |
| message | Object of [Message](https://docs.bale.ai/safir#message-structure) | خیر | اطلاعات پیام |
| otp\_message | Object of [OTPMessage](https://docs.bale.ai/safir#otp-message-structure) | خیر | اطلاعات ارسال پیام رمز یکبار مصرف |
| is\_secure | Boolean | خیر | برای ارسال پیام رمزدار مقدار این فیلد را برابر با `true` قرار دهید |

* * *

#### ساختار `Message` [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-message)

| فیلد | نوع | اجباری | توضیح |
| --- | --- | --- | --- |
| text | String | خیر | متن پیام ارسالی |
| file\_id | String | خیر | آیدی فایلی که از طریق [upload\_file](https://docs.bale.ai/safir#upload-file-section) دریافت کرده‌اید |
| copy\_text | String | خیر | با مقداردهی این فیلد، کاربر میتواند با کلیک بر روی دکمه رونوشت مقدار را کپی کند. |
| reply\_markup | Object of [ReplyMarkup](https://docs.bale.ai/safir#reply-markup-structure) | خیر | صفحه‌کلید inline که به یک پیام پیوست شده است. |

* * *

#### ساختار `ReplyMarkup` [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-replymarkup)

| فیلد | نوع | اجباری | توضیح |
| --- | --- | --- | --- |
| inline\_keyboard | Array of Array of [InlineKeyboardButton](https://docs.bale.ai/safir#inline-button-structure) | بله | آرایه‌ای از آرایه دکمه‌های شیشه‌ای. هر آرایه داخلی یک ردیف از دکمه‌ها را تشکیل می‌دهد. |

* * *

#### ساختار `InlineKeyboardButton` [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-inlinekeyboardbutton)

| فیلد | نوع | اجباری | توضیح |
| --- | --- | --- | --- |
| text | String | بله | متن نمایشی دکمه |
| url | String | خیر | آدرسی که با فشردن دکمه باید باز شود. |
| web\_app | Object of [WebAppInfo](https://docs.bale.ai/safir#web-app-info-structure) | خیر | اطلاعات مینی‌اپی که با فشردن دکمه باز می‌شود. |
| copy\_text | String | خیر | متنی که با فشردن دکمه رونوشت می‌شود. |

> **توجه:** از میان فیلدهای `url`، `web_app` و `copy_text` باید حداقل یکی مقداردهی شده باشد.

* * *

#### ساختار `WebAppInfo` [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-webappinfo)

| فیلد | نوع | اجباری | توضیح |
| --- | --- | --- | --- |
| url | String | بله | حاوی اطلاعات لازم در مورد مینی‌اپی است که با فشردن دکمه توسط کاربر باز می‌شود. |

* * *

#### ساختار `OTPMessage` [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-otpmessage)

| فیلد | نوع | اجباری | توضیح |
| --- | --- | --- | --- |
| otp | String | بله | متن رمز یکبار مصرف ارسالی. در حال حاضر تنها رمز های عددی پشتیبانی می‌شوند. |

* * *

#### ساختار شماره تماس‌های ارسالی [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-%D8%B4%D9%85%D8%A7%D8%B1%D9%87-%D8%AA%D9%85%D8%A7%D8%B3%D9%87%D8%A7%DB%8C-%D8%A7%D8%B1%D8%B3%D8%A7%D9%84%DB%8C)

برای استفاده از سرویس ارسال پیام، شماره‌های ارسالی باید با پیش شمارٔه ،۹۸ ۹۸\+ شروع شود و شامل ده رقم
بعد از پیش شماره باشد. هرگونه کاراکترهای اضافی مانند خط، فاصله و نیمخط و … در شماره تلفن باعث دریافت
خطای شماره تماس نامعتبر خواهد شد

✅ نمونه صحیح:

- `989196111003`
- `+98919611003`

❌ نمونه ناصحیح:

- `09196111003`
- `0919-611-1003`
- `9196111003`

* * *

### ساختار خروجی ارسال پیام [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-%D8%AE%D8%B1%D9%88%D8%AC%DB%8C-%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85)

| فیلد | نوع | توضیح |
| --- | --- | --- |
| message\_id | String | شناسه پیام (برای استفاده در سرویس‌های دیگر) |
| error\_data | Array of ErrorInfo | لیست خطاها |

* * *

#### ساختار `ErrorInfo` [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-errorinfo)

| فیلد | نوع | توضیح |
| --- | --- | --- |
| phone\_number | String | شماره‌ای که خطا برایش رخ داده |
| code | Integer | کد خطا |
| description | String | توضیح خطا |

* * *

#### مقادیر `Error Code` [Permalink for this section](https://docs.bale.ai/safir\#%D9%85%D9%82%D8%A7%D8%AF%DB%8C%D8%B1-error-code)

| کد | نام | توضیح |
| --- | --- | --- |
| 2 | InternalServerError | خطای داخلی سرور |
| 3 | RateLimitExceeded | بیش از حد مجاز پیام ارسال شده |
| 4 | InvalidInput | ورودی JSON نامعتبر |
| 8 | InvalidPhone | شماره اشتباه |
| 17 | NotBaleUser | کاربر اکانت بله ندارد |
| 20 | PaymentRequired | اعتبار کافی وجود ندارد |
| 21 | MaximumContactLimitReached | به محدودیت تعداد مخاطبین بازو رسیده‌اید |

* * *

### نحوه استفاده از سرویس ارسال پیام [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D8%AD%D9%88%D9%87-%D8%A7%D8%B3%D8%AA%D9%81%D8%A7%D8%AF%D9%87-%D8%A7%D8%B2-%D8%B3%D8%B1%D9%88%DB%8C%D8%B3-%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85)

این api به شما اجازه میدهد که انواع مختلفی از پیامها را تنها با تغییر در مقادیر درخواست، ارسال کنید. در
ادامه نحوه ارسال انواع پیامهای مختلف توضیح داده میشود.

#### ارسال پیام متنی [Permalink for this section](https://docs.bale.ai/safir\#%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85-%D9%85%D8%AA%D9%86%DB%8C)

برای ارسال پیام متنی کافیست Body ریکوئست را به صورت زیر مقداردهی کنید. دقت کنید text را میتوانید به
صورت دلخواه تعیین کنید. به جای >message-text-your >متن مورد نظر خود برای ارسال پیام را قرار دهید

##### نمونه JSON [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-json)

```

{
  "request_id": "<random-generated-string>",
  "bot_id": <your-sender-bot-id>,
  "phone_number": "<destination-phone-number>",
  "message_data": {
    "message": {
      "text": "<your-text-message>"
    }
  }
}
```

##### نمونه Curl [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-curl)

```

curl --location 'https://safir.bale.ai/api/v3/send_message' --header 'api-access-key: <user-api-access-key>' --header 'Content-Type: application/json' --data '{
  "request_id": "absdfgesjgo",
  "bot_id": 123456789,
  "phone_number": "989123456789",
  "message_data": {
    "message": {
      "text": "test text message"
    }
  }
}'
```

✅ پاسخ:

```

{
  "message_id": "523e6875-7c41-491b-8460-04b33039d7fc",
  "error_data": null
}
```

* * *

#### ارسال پیام چندرسانه‌ای [Permalink for this section](https://docs.bale.ai/safir\#%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85-%DA%86%D9%86%D8%AF%D8%B1%D8%B3%D8%A7%D9%86%D9%87%D8%A7%DB%8C)

برای ارسال پیام چندرسانه‌ای از قبیل عکس یا ویدیو، ابتدا باید با استفاده از [سرویس upload file](https://docs.bale.ai/safir#upload-file-section)،
فایل مورد نظر
خود را آپلود کنید و شناسٔه یکتای فایل خود را دریافت کنید. سپس با مقداردهی آن به صورتی که در زیر توضیح
داده شده است می‌توانید پیام خود را ارسال کنید.

##### نمونه JSON [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-json-1)

```

{
  "request_id": "<random-generated-string>",
  "bot_id": <your-sender-bot-id>,
  "phone_number": "<destination-phone-number>",
  "message_data": {
    "message": {
      "text": "<your-message-caption>",
      "file_id": "<your-file-id>"
    }
  }
}
```

##### نمونه Curl [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-curl-1)

```

curl --location 'https://safir.bale.ai/api/v3/send_message' --header 'api-access-key: <user-api-access-key>' --header 'Content-Type: application/json' --data '{
  "request_id": "absdfgesjgo",
  "bot_id": 123456789,
  "phone_number": "989123456789",
  "message_data": {
    "message": {
      "text": "test caption",
      "file_id": "987141dd2672149..."
    }
  }
}'
```

✅ پاسخ:

```

{
  "message_id": "523e6875-7c41-491b-8460-04b33039d7fc",
  "error_data": null
}
```

* * *

#### ارسال پیام رمزدار [Permalink for this section](https://docs.bale.ai/safir\#%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85-%D8%B1%D9%85%D8%B2%D8%AF%D8%A7%D8%B1)

پیام رمزدار قابلیتی‌ست که از آن می‌توان برای ارسال پیام‌های محرمانه توسط بازوها استفاده کرد. این نوع
پیام، لایه‌ای از امنیت و حریم خصوصی را برای محتوای ارسالی فراهم می‌کند. برای مشاهدٔه محتوای یک پیام
رمزدار، کاربر باید یک رمز عبور صحیح را وارد کند. این ویژگی برای پیام‌هایی که در آن اطلاعات حساس، محرمانه یا
شخصی ارسال می‌شوند، بسیار مفید است.
برای استفاده از این قابلیت، فارغ از نوع پیامی که قصد ارسال آن را دارید، کافیست فیلد مخصوص آن را فعال
کنید تا پیام شما با این قابلیت ارسال شود.

##### نمونه JSON پیام متنی [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-json-%D9%BE%DB%8C%D8%A7%D9%85-%D9%85%D8%AA%D9%86%DB%8C)

```

{
  "request_id": "<random-generated-string>",
  "bot_id": <your-sender-bot-id>,
  "phone_number": "<destination-phone-number>",
  "message_data": {
    "is_secure": true,
    "message": {
      "text": "<your-text-message>"
    }
  }
}
```

##### نمونه JSON پیام چندرسانه‌ای [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-json-%D9%BE%DB%8C%D8%A7%D9%85-%DA%86%D9%86%D8%AF%D8%B1%D8%B3%D8%A7%D9%86%D9%87%D8%A7%DB%8C)

```

{
  "request_id": "<random-generated-string>",
  "bot_id": <your-sender-bot-id>,
  "phone_number": "<destination-phone-number>",
  "message_data": {
    "is_secure": true,
    "message": {
      "text": "<your-message-caption>",
      "file_id": "<your-file-id>"
    }
  }
}
```

##### نمونه Curl پیام متنی [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-curl-%D9%BE%DB%8C%D8%A7%D9%85-%D9%85%D8%AA%D9%86%DB%8C)

```

curl --location 'https://safir.bale.ai/api/v3/send_message' --header 'api-access-key: <user-access-token>' --header 'Content-Type: application/json' --data '{
  "request_id": "absdfgesjgo",
  "bot_id": 123456789,
  "phone_number": "989123456789",
  "message_data": {
    "is_secure": true,
    "message": {
      "text": "test text message"
    }
  }
}'
```

✅ پاسخ:

```

{
  "message_id": "523e6875-7c41-491b-8460-04b33039d7fc",
  "error_data": null
}
```

* * *

#### ارسال پیام رمز یکبار مصرف [Permalink for this section](https://docs.bale.ai/safir\#%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85-%D8%B1%D9%85%D8%B2-%DB%8C%DA%A9%D8%A8%D8%A7%D8%B1-%D9%85%D8%B5%D8%B1%D9%81)

برای ارسال پیام رمز یکبار مصرف (OTP) نوع پیام متفاوتی تعریف شده است که از طریق مقدار دهی اطلاعات آن، پیام OTP با امکانات
ویژه ارسال می‌شود. با استفاده از این ویژگی، پیام شامل رمز یکبار مصرف در [بازوی رمز یکبار‌مصرف بله](https://ble.ir/verification_code_bot)
ارسال می‌شود. همچنین به صورت خودکار نام بازوی معرفی شده شما و دکمه رونوشت otp به پیام ارسالی اضافه می شود. فرمت پیام ارسالی نهایی به صورت زیر است:

```

رمز یک‌بارمصرف شما: 123456

⚠️ هشدار!‌
لطفا از هویت ارسال کننده کد اطمینان حاصل فرمایید.

از طرف: بازوی رسمی کالابرگ
```

نحوه استفاده از این قابلیت در ادامه توضیح داده می‌شود.

##### نمونه JSON [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-json-2)

```

{
  "request_id": "<random-generated-string>",
  "bot_id": <your-sender-bot-id>, //بازویی که میخواهید نام آن در پیام ارسالی اضافه شود.
  "phone_number": "<destination-phone-number>",
  "message_data": {
    "otp_message": {
      "otp": "<your-OTP>"
    }
  }
}
```

##### نمونه Curl [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-curl-2)

```

curl --location 'https://safir.bale.ai/api/v3/send_message' --header 'api-access-key: <user-api-access-key>' --header 'Content-Type: application/json' --data '{
  "request_id": "absdfgesjgo",
  "bot_id": 123456789,
  "phone_number": "989123456789",
  "message_data": {
    "otp_message": {
      "otp": "123456"
    }
  }
}'
```

✅ پاسخ:

```

{
  "message_id": "BvQjaR.fIKt7kH.EXTddgYduJ2"
}
```

* * *

#### ارسال پیام با دکمه‌های شیشه‌ای [Permalink for this section](https://docs.bale.ai/safir\#%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85-%D8%A8%D8%A7-%D8%AF%DA%A9%D9%85%D9%87%D9%87%D8%A7%DB%8C-%D8%B4%DB%8C%D8%B4%D9%87%D8%A7%DB%8C)

با استفاده از فیلد `reply_markup` می‌توان یک صفحه‌کلید شیشه‌ای (دکمه‌های تعاملی زیر پیام) به پیام ارسالی پیوست کرد. هر دکمه می‌تواند یکی از سه عملکرد باز کردن لینک (`url`)، باز کردن مینی‌اپ (`web_app`) یا کپی متن (`copy_text`) را داشته باشد.

##### نمونه JSON (دکمه آدرس) [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-json-%D8%AF%DA%A9%D9%85%D9%87-%D8%A2%D8%AF%D8%B1%D8%B3)

```

{
  "request_id": "<random-generated-string>",
  "bot_id": <your-sender-bot-id>,
  "phone_number": "<destination-phone-number>",
  "message_data": {
    "message": {
      "text": "<your-text-message>",
      "reply_markup": {
        "inline_keyboard": [
          [
            { "text": "مشاهده سایت", "url": "https://bale.ai" }
          ]
        ]
      }
    }
  }
}
```

##### نمونه Curl (دکمه آدرس) [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-curl-%D8%AF%DA%A9%D9%85%D9%87-%D8%A2%D8%AF%D8%B1%D8%B3)

```

curl --location 'https://safir.bale.ai/api/v3/send_message' --header 'api-access-key: <user-api-access-key>' --header 'Content-Type: application/json' --data '{
  "request_id": "absdfgesjgo",
  "bot_id": 123456789,
  "phone_number": "989123456789",
  "message_data": {
    "message": {
      "text": "برای اطلاعات بیشتر روی دکمه زیر کلیک کنید.",
      "reply_markup": {
        "inline_keyboard": [
          [
            { "text": "مشاهده سایت", "url": "https://bale.ai" }
          ]
        ]
      }
    }
  }
}'
```

✅ پاسخ:

```

{
  "message_id": "523e6875-7c41-491b-8460-04b33039d7fc",
  "error_data": null
}
```

* * *

#### ارسال پیام با قالب پیام [Permalink for this section](https://docs.bale.ai/safir\#%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85-%D8%A8%D8%A7-%D9%82%D8%A7%D9%84%D8%A8-%D9%BE%DB%8C%D8%A7%D9%85)

ارسال پیام با قالب پیام، قابلیتی است که به ارسال‌کننده اجازه می‌دهد پیام مورد نظر خود را با مقادیر دلخواه پر کرده و به شماره مقصد ارسال کند.

این ویژگی به سازمان‌ها امکان می‌دهد پیام‌های تبلیغاتی و خدماتی خود را از یکدیگر تفکیک کرده و هر دسته با قیمت‌گذاری متفاوت محاسبه شود.

**توجه:**
قالب پیام باید ابتدا در پنل کسب‌وکار بله ایجاد شده و پس از تأیید تیم پشتیبانی قابل استفاده خواهد بود. برای ارسال پیام، از `template_id` تعریف‌شده برای قالب استفاده کنید.

##### نمونه JSON [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-json-3)

```

{
  "request_id": "<random-generated-string>",
  "bot_id": <your-sender-bot-id>,
  "phone_number": "<destination-phone-number>",
  "message_data": {
    "template_message": {
      "template_id": "<template-message-id>",
      "text_fields": {
        "<field_1>": "<value-1>",
        "<field_2>": "<value-2>",
        "<field_3>": "<value-3>",
        "<field_4>": "<value-4>"
      }
    }
  }
}
```

##### نمونه JSON پیام قالبی رمزدار [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-json-%D9%BE%DB%8C%D8%A7%D9%85-%D9%82%D8%A7%D9%84%D8%A8%DB%8C-%D8%B1%D9%85%D8%B2%D8%AF%D8%A7%D8%B1)

برای ارسال قالب پیام به‌صورت رمزدار، کافی است فیلد `is_secure` را برابر `true` قرار دهید.

```

{
  "request_id": "<random-generated-string>",
  "bot_id": <your-sender-bot-id>,
  "phone_number": "<destination-phone-number>",
  "message_data": {
    "is_secure": true,
    "template_message": {
      "template_id": "<template-message-id>",
      "text_fields": {
        "<field_1>": "<value-1>",
        "<field_2>": "<value-2>",
        "<field_3>": "<value-3>",
        "<field_4>": "<value-4>"
      }
    }
  }
}
```

فرض کنید قالب پیام زیر در پنل کسب‌وکار ایجاد شده است:

```

سلام آقای/خانم {{name}}

برای حساب شما مقدار {{credit}} ریال، تخفیف در نظر گرفته شده است.
```

##### نمونه Curl [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-curl-3)

```

curl --location 'https://safir.bale.ai/api/v3/send_message' \
--header 'api-access-key: <user-access-token>' \
--header 'Content-Type: application/json' \
--data '{
  "request_id": "absdfgesjgo",
  "bot_id": 123456789,
  "phone_number": "989123456789",
  "message_data": {
    "is_secure": true,
    "template_message": {
      "template_id": "asdfg",
      "text_fields": {
        "name": "علی حسینی",
        "credit": "۵۰۰۰۰"
      }
    }
  }
}'
```

✅ پاسخ:

```

{
  "message_id": "523e6875-7c41-491b-8460-04b33039d7fc",
  "error_data": null
}
```

**نکته:** کلیدهای موجود در `text_fields` باید **دقیقاً** مطابق نام فیلدهای تعریف‌شده در قالب پیام در پنل کسب‌وکار باشند. در غیر این صورت درخواست با خطا مواجه خواهد شد.

* * *

## سرویس بارگذاری فایل [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%B1%D9%88%DB%8C%D8%B3-%D8%A8%D8%A7%D8%B1%DA%AF%D8%B0%D8%A7%D8%B1%DB%8C-%D9%81%D8%A7%DB%8C%D9%84)

برای مشخص کردن یک فایل در apiهای مختلف لازم است که ابتدا این فایل بارگذاری شود و سپس از آیدی فایل
آپلود شده، در دیگر apiها استفاده شود. به این منظور api زیر مورد استفاده قرار می‌گیرد

### آدرس سرویس [Permalink for this section](https://docs.bale.ai/safir\#%D8%A2%D8%AF%D8%B1%D8%B3-%D8%B3%D8%B1%D9%88%DB%8C%D8%B3)

```

Protocol: https
Method: POST
Type: FormData
Url: https://safir.bale.ai/api/v3/upload_file
```

### ساختار ورودی [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-%D9%88%D8%B1%D9%88%D8%AF%DB%8C)

| فیلد | نوع | اجباری | توضیح |
| --- | --- | --- | --- |
| api-access-key (Header) | String | بله | برای احراز هویت لازم است این فیلد را مقداردهی کنید. `Key Access Api` سازمان پس از ساخت سفیر در [پنل کسب و کار بله](https://business.bale.ai/) در اختیار شما قرار می‌گیرد. |
| file (Body) | Multipart file | بله | فایل آپلودی (حداکثر 500MB) |

* * *

### ساختار خروجی [Permalink for this section](https://docs.bale.ai/safir\#%D8%B3%D8%A7%D8%AE%D8%AA%D8%A7%D8%B1-%D8%AE%D8%B1%D9%88%D8%AC%DB%8C)

| فیلد | نوع | توضیح |
| --- | --- | --- |
| file\_id | String | شناسه یکتای فایل آپلود شده |
| error | ErrorInfo | اطلاعات خطا |

* * *

### نمونه Curl [Permalink for this section](https://docs.bale.ai/safir\#%D9%86%D9%85%D9%88%D9%86%D9%87-curl-4)

```

curl --location 'https://safir.bale.ai/api/v3/upload_file' /
 --header 'api-access-key:<user-access-token>' /
 --form 'file=@"<file-path>"'
```

✅ پاسخ:

```

{
  "file_id": "987141dd2672149..."
}
```

* * *

## مدیریت انواع خطا در سرویس ارسال پیام [Permalink for this section](https://docs.bale.ai/safir\#%D9%85%D8%AF%DB%8C%D8%B1%DB%8C%D8%AA-%D8%A7%D9%86%D9%88%D8%A7%D8%B9-%D8%AE%D8%B7%D8%A7-%D8%AF%D8%B1-%D8%B3%D8%B1%D9%88%DB%8C%D8%B3-%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85)

- تمام سرویس‌ها دارای فیلد `error_data` هستند.
- ساختار آن برابر با `ErrorInfo` تعریف‌شده در بخش 1.3.1 است.
- در برخی سرویس‌ها ممکن است فقط یک خطا برگردد، ولی در سرویس ارسال پیام برای هر شماره می‌تواند خطای جداگانه وجود داشته
  باشد.

* * *

## مدیریت اثر یکسان ارسال پیام (Idempotency) [Permalink for this section](https://docs.bale.ai/safir\#%D9%85%D8%AF%DB%8C%D8%B1%DB%8C%D8%AA-%D8%A7%D8%AB%D8%B1-%DB%8C%DA%A9%D8%B3%D8%A7%D9%86-%D8%A7%D8%B1%D8%B3%D8%A7%D9%84-%D9%BE%DB%8C%D8%A7%D9%85-idempotency)

- برای جلوگیری از ارسال تکراری پیام از فیلد `request_id` استفاده کنید.
- در صورتی که همان `request_id` دوباره ارسال شود → پیام تکراری ارسال نمی‌شود.
- این فیلد اختیاری است، ولی توصیه می‌شود همیشه استفاده شود.

* * *