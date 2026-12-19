# پیوندهای بله

با پیوندهای `ble.ir` می‌توانید کاربر را مستقیم به بخشی از بله ببرید: گفتگو با یک کاربر یا
بازو، یک پیام مشخص، پیش‌نمایش یک گروه، مینی‌اپ یک بازو یا صفحهٔ اشتراک‌گذاری. وقتی کاربر در
کلاینت بله روی این پیوندها می‌زند، بخش موردنظر در خود بله باز می‌شود.

در متن پیام‌ها می‌توانید پیوند را با `https://` یا بدون آن بنویسید؛ برای مثال `https://ble.ir/botfather`
و `ble.ir/botfather` هر دو کار می‌کنند. مقدار پارامترهای query را
[URL-encode](https://en.wikipedia.org/wiki/Percent-encoding) کنید.

## پیوند نام کاربری [Permalink for this section](https://docs.bale.ai/links\#%D9%BE%DB%8C%D9%88%D9%86%D8%AF-%D9%86%D8%A7%D9%85-%DA%A9%D8%A7%D8%B1%D8%A8%D8%B1%DB%8C)

```

https://ble.ir/<username>
```

گفتگو با کاربر، بازو، گروه یا کانالی را باز می‌کند که نام کاربری عمومی `username` را دارد.

| **نام** | **اختیاری** | **توضیحات** |
| --- | --- | --- |
| `username` | الزامی | نام کاربری عمومی، بدون `@`. فقط شامل حروف لاتین، عدد و `_` است. |

نمونه:

```

https://ble.ir/botfather
```

## پیوند پیام [Permalink for this section](https://docs.bale.ai/links\#%D9%BE%DB%8C%D9%88%D9%86%D8%AF-%D9%BE%DB%8C%D8%A7%D9%85)

```

https://ble.ir/<username>/<message_id>/<date>
https://ble.ir/post/<group_id>/<message_id>/<date>
```

گفتگو را باز می‌کند و به پیام مشخص‌شده می‌رود.

- قالب اول برای پیام‌های گروه‌ها و کانال‌هایی است که نام کاربری عمومی دارند.
- قالب دوم برای پیام‌های گروه‌ها و کانال‌های بدون نام کاربری است و فقط برای اعضای همان گروه یا
  کانال باز می‌شود.

`message_id` و `date` با هم یک پیام را مشخص می‌کنند. این پیوندها را خودتان نسازید؛ آن‌ها را با
گزینهٔ کپی پیوند در منوی پیام، از کلاینت بله بردارید.

## پیوند دعوت [Permalink for this section](https://docs.bale.ai/links\#%D9%BE%DB%8C%D9%88%D9%86%D8%AF-%D8%AF%D8%B9%D9%88%D8%AA)

```

https://ble.ir/join/<token>
```

پیش‌نمایش یک گروه یا کانال را نشان می‌دهد تا کاربر بتواند عضو آن شود. با این پیوند می‌توانید
کاربران را به گروه‌ها و کانال‌های بدون نام کاربری هم دعوت کنید.

| **نام** | **اختیاری** | **توضیحات** |
| --- | --- | --- |
| `token` | الزامی | شناسهٔ پیوند دعوت گروه یا کانال |

مدیران گروه یا کانال این پیوند را از تنظیمات آن دریافت می‌کنند. بازوها هم با متدهای
[createChatInviteLink](https://docs.bale.ai/#createchatinvitelink)، [exportChatInviteLink](https://docs.bale.ai/#exportchatinvitelink) و
[revokeChatInviteLink](https://docs.bale.ai/#revokechatinvitelink) پیوند دعوت می‌سازند یا باطل می‌کنند.

## پیوند شروع بازو [Permalink for this section](https://docs.bale.ai/links\#%D9%BE%DB%8C%D9%88%D9%86%D8%AF-%D8%B4%D8%B1%D9%88%D8%B9-%D8%A8%D8%A7%D8%B2%D9%88)

```

https://ble.ir/<bot_username>?start=<parameter>
```

گفتگو با بازو را باز می‌کند و پیام `/start <parameter>` را برای بازو می‌فرستد. اگر `parameter`
خالی باشد، فقط `/start` فرستاده می‌شود.

| **نام** | **اختیاری** | **توضیحات** |
| --- | --- | --- |
| `bot_username` | الزامی | نام کاربری بازو |
| `parameter` | اختیاری | مقداری که بعد از `/start` فرستاده می‌شود |

از این پارامتر برای شناختن منبع ورود کاربر، مانند یک کمپین یا یک پیوند معرفی، یا برای باز کردن
بخش مشخصی از بازو استفاده کنید. بازو این مقدار را در متن پیام `/start` دریافت می‌کند.

نمونه:

```

https://ble.ir/sample_bot?start=campaign_42
```

با این پیوند، پیام `/start campaign_42` برای بازوی `sample_bot` فرستاده می‌شود.

## پیوند افزودن بازو به گروه [Permalink for this section](https://docs.bale.ai/links\#%D9%BE%DB%8C%D9%88%D9%86%D8%AF-%D8%A7%D9%81%D8%B2%D9%88%D8%AF%D9%86-%D8%A8%D8%A7%D8%B2%D9%88-%D8%A8%D9%87-%DA%AF%D8%B1%D9%88%D9%87)

```

https://ble.ir/<bot_username>?startgroup
```

این پیوند فهرست گروه‌هایی را باز می‌کند که کاربر مدیر آن‌هاست و اجازهٔ افزودن بازو دارد.
با انتخاب یک گروه، بازو به آن اضافه می‌شود و گفتگوی گروه باز می‌شود.
به‌جای `bot_username` نام کاربری بازو را بدون `@` قرار دهید.

نمونه:

```

https://ble.ir/example_bot?startgroup
```

این قابلیت در حال حاضر فقط در نسخهٔ وب بله در دسترس است.

## پیوند مینی‌اپ [Permalink for this section](https://docs.bale.ai/links\#%D9%BE%DB%8C%D9%88%D9%86%D8%AF-%D9%85%DB%8C%D9%86%DB%8C%D8%A7%D9%BE)

```

https://ble.ir/<bot_username>?startapp
https://ble.ir/<bot_username>?startapp=<start_param>
https://ble.ir/<bot_username>?startapp=<start_param>&mode=<mode>
```

[مینی‌اپ اصلی](https://docs.bale.ai/miniapp#%D9%85%DB%8C%D9%86%DB%8C%D8%A7%D9%BE-%D8%A7%D8%B5%D9%84%DB%8C) بازو را مستقیم باز می‌کند؛ کاربر لازم نیست گفتگو با بازو را
شروع کرده باشد.

| **نام** | **اختیاری** | **توضیحات** |
| --- | --- | --- |
| `bot_username` | الزامی | نام کاربری بازو |
| `start_param` | اختیاری | مقداری که به مینی‌اپ داده می‌شود. مینی‌اپ آن را در پارامتر `tgWebAppStartParam` و در `start_param` از `initData` می‌خواند. |
| `mode` | اختیاری | `fullscreen` برای نمایش تمام‌صفحه یا `compact` برای نمایش در ابعاد کوچک‌تر |

نمونه:

```

https://ble.ir/@example_bot?startapp=order_1024&mode=compact
```

## پیوندهای مستقیم مینی‌اپ [Permalink for this section](https://docs.bale.ai/links\#%D9%BE%DB%8C%D9%88%D9%86%D8%AF%D9%87%D8%A7%DB%8C-%D9%85%D8%B3%D8%AA%D9%82%DB%8C%D9%85-%D9%85%DB%8C%D9%86%DB%8C%D8%A7%D9%BE)

برای یک بازو می‌توانید چند پیوند مستقیم با نام‌ها و آدرس‌های مقصد مستقل تعریف کنید. هر پیوند،
مینی‌اپ ثبت‌شده برای همان نام را باز می‌کند و تنظیمات مینی‌اپ اصلی یا دکمه منوی بازو را تغییر نمی‌دهد.

```

https://ble.ir/<bot_username>/<short_name>
https://ble.ir/<bot_username>/<short_name>?startapp
https://ble.ir/<bot_username>/<short_name>?startapp=<start_param>
```

برای مثال، پیوند `https://ble.ir/example_bot/shop` مینی‌اپی را باز می‌کند که مالک بازوی
`example_bot` با نام `shop` ثبت کرده است. برای سازگاری با نسخه‌های قدیمی‌تر اندروید و وب،
پارامتر `startapp` را هم قرار دهید: `https://ble.ir/example_bot/shop?startapp`.

اگر `startapp` مقدار غیرخالی داشته باشد، این مقدار در پارامتر `tgWebAppStartParam` به مینی‌اپ
منتقل می‌شود.

مالک بازو می‌تواند این پیوندها را در بخش **پیوندهای مستقیم مینی‌اپ** [@botfather](https://ble.ir/botfather) تنظیم کند.

## پیوند اشتراک‌گذاری [Permalink for this section](https://docs.bale.ai/links\#%D9%BE%DB%8C%D9%88%D9%86%D8%AF-%D8%A7%D8%B4%D8%AA%D8%B1%D8%A7%DA%A9%DA%AF%D8%B0%D8%A7%D8%B1%DB%8C)

```

https://ble.ir/share?url=<url>&text=<text>
```

فهرست گفتگوهای کاربر را باز می‌کند. پس از انتخاب یک گفتگو، `url` و `text` در کادر نوشتن پیام آن
گفتگو قرار می‌گیرند و کاربر می‌تواند پیش از ارسال، آن‌ها را ویرایش کند. پیام بدون تأیید کاربر
فرستاده نمی‌شود.

| **نام** | **اختیاری** | **توضیحات** |
| --- | --- | --- |
| `url` | اختیاری | نشانی‌ای که به اشتراک گذاشته می‌شود |
| `text` | اختیاری | متنی که بعد از نشانی قرار می‌گیرد |

قالب `https://ble.ir/share/url?url=<url>&text=<text>` هم پذیرفته می‌شود و همین رفتار را دارد.

از این پیوند برای ساختن دکمهٔ «اشتراک‌گذاری در بله» در وب‌سایت خود استفاده کنید:

```

<a href="https://ble.ir/share?url=https%3A%2F%2Fdocs.bale.ai&text=%D9%85%D8%B3%D8%AA%D9%86%D8%AF%D8%A7%D8%AA%20%D8%A8%D9%84%D9%87">
  اشتراک‌گذاری در بله
</a>
```

برای ساختن پیوند در کد، مقدارها را encode کنید:

```

const shareLink =
  "https://ble.ir/share?" +
  new URLSearchParams({ url: "https://docs.bale.ai", text: "مستندات بله" });
```