// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/**
 * UI copy translation (English ↔ Chinese).
 *
 * The English source text is the message id — `t('Save Changes')` — a
 * gettext-style choice. It keeps every call self-describing (no invented key
 * to look up in a second file), leaves the working diff to the one string a
 * translator changes, and makes an untranslated string fall back to English
 * instead of rendering a key. `messages/zh.ts` holds the Chinese for each
 * source string.
 *
 * Only *interface* copy goes through here. Data the system stores or the
 * model writes (terms, descriptions, SQL, conversation content, names) is
 * rendered verbatim in either language.
 *
 * This module is pure and importable from anywhere (client components, server
 * components, tests). The React binding lives in `provider.tsx`.
 */

import { zh } from './messages/zh';

export const LOCALES = ['en', 'zh'] as const;
export type Locale = (typeof LOCALES)[number];

export const DEFAULT_LOCALE: Locale = 'en';

/** Cookie mirror of the account preference, so signed-out pages follow the last choice. */
export const LOCALE_COOKIE = 'ao-locale';

/** Value for `<html lang>`; the only place a locale maps to a BCP 47 tag. */
export const HTML_LANG: Record<Locale, string> = {
	en: 'en',
	zh: 'zh-CN',
};

export const isLocale = (value: unknown): value is Locale => value === 'en' || value === 'zh';

export type TranslationVars = Record<string, string | number>;
export type TFunction = (source: string, vars?: TranslationVars) => string;

/**
 * Fills `{name}` placeholders from `vars`. Placeholders without a matching
 * variable are left untouched, so text that merely contains braces (SQL,
 * JSON examples) survives a call that passes no variables.
 */
export const interpolate = (template: string, vars?: TranslationVars): string => {
	if (!vars) return template;
	return template.replace(/\{(\w+)\}/g, (match, name: string) =>
		Object.prototype.hasOwnProperty.call(vars, name) ? String(vars[name]) : match,
	);
};

/** The Chinese text for a source string, if one was written; otherwise the source itself. */
export const translateSource = (locale: Locale, source: string): string =>
	locale === 'zh' ? (zh[source] ?? source) : source;

/** Translate one source string for `locale` and fill its variables. */
export const translate = (locale: Locale, source: string, vars?: TranslationVars): string =>
	interpolate(translateSource(locale, source), vars);

/** True when the message id has a Chinese translation (used by the coverage test/script). */
export const hasChinese = (source: string): boolean => Object.prototype.hasOwnProperty.call(zh, source);
