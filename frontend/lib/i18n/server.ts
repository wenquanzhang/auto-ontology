// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/**
 * Server-side locale lookup for server components and `generateMetadata`.
 *
 * Precedence: the signed-in account's saved preference; otherwise English for
 * a signed-in account; otherwise (only when signed out) the `ao-locale` cookie
 * mirror set by the last switch, so /login, /invite and /oauth screens follow
 * the choice too. The cookie never overrides an account's own preference.
 */

import { cache } from 'react';
import { cookies } from 'next/headers';
import { getCurrentSession } from '@/auth/auth-guards';
import {
	DEFAULT_LOCALE,
	isLocale,
	LOCALE_COOKIE,
	translate,
	type Locale,
	type TFunction,
} from './index';

type LanguageCarrier = { user?: { language?: string | null } } | null | undefined;

/** The locale a session carries, or `null` when the account never chose one. */
export const localeFromSession = (session: LanguageCarrier): Locale | null => {
	const language = session?.user?.language;
	return isLocale(language) ? language : null;
};

/** The signed-out fallback: the cookie mirror, else English. */
export const getCookieLocale = async (): Promise<Locale> => {
	const value = (await cookies()).get(LOCALE_COOKIE)?.value;
	return isLocale(value) ? value : DEFAULT_LOCALE;
};

/**
 * Resolve the locale from a session the caller already read. Lets the root
 * layout reuse its session lookup instead of asking for it twice.
 */
export const resolveLocale = async (session: LanguageCarrier): Promise<Locale> => {
	const accountLocale = localeFromSession(session);
	if (accountLocale) return accountLocale;
	if (session) return DEFAULT_LOCALE;
	return getCookieLocale();
};

/** The locale for the current request (memoized per server render). */
export const getLocale = cache(async (): Promise<Locale> => {
	return resolveLocale(await getCurrentSession());
});

/** A `t` bound to the request's locale, for server components. */
export const getServerT = async (): Promise<TFunction> => {
	const locale = await getLocale();
	return (source, vars) => translate(locale, source, vars);
};
