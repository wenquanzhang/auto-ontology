// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import {
	createContext,
	useCallback,
	useContext,
	useEffect,
	useMemo,
	useState,
	type ReactNode,
} from 'react';
import {
	DEFAULT_LOCALE,
	HTML_LANG,
	LOCALE_COOKIE,
	translate,
	type Locale,
	type TFunction,
} from './index';

type I18nContextValue = {
	locale: Locale;
	t: TFunction;
	setLocale: (locale: Locale) => void;
};

const fallbackTranslate: TFunction = (source, vars) => translate(DEFAULT_LOCALE, source, vars);

const I18nContext = createContext<I18nContextValue>({
	locale: DEFAULT_LOCALE,
	t: fallbackTranslate,
	setLocale: () => {},
});

/**
 * Holds the active locale for the client tree. `initialLocale` comes from the
 * root layout (account preference, or the cookie mirror on signed-out pages);
 * changing it later (e.g. after `router.refresh()`) re-syncs the state.
 *
 * `setLocale` is the instant, local half of a switch: it updates the context
 * (every `useT()` consumer re-renders), `<html lang>` and the cookie mirror.
 * Persisting the choice to the account belongs to `useLanguage`, which calls
 * it after the server accepted the new value.
 */
export const LocaleProvider = ({
	initialLocale,
	children,
}: {
	initialLocale: Locale;
	children: ReactNode;
}) => {
	const [locale, setLocaleState] = useState<Locale>(initialLocale);
	const [seenInitialLocale, setSeenInitialLocale] = useState<Locale>(initialLocale);

	// A later server render (e.g. after `router.refresh()`) is the source of truth for the
	// account's language: reset the local state when `initialLocale` changes. This is the
	// "adjust state when a prop changes" pattern, which React recommends over an effect.
	if (initialLocale !== seenInitialLocale) {
		setSeenInitialLocale(initialLocale);
		setLocaleState(initialLocale);
	}

	useEffect(() => {
		document.documentElement.lang = HTML_LANG[locale];
	}, [locale]);

	const setLocale = useCallback((next: Locale) => {
		setLocaleState(next);
		document.documentElement.lang = HTML_LANG[next];
		try {
			document.cookie = `${LOCALE_COOKIE}=${next}; path=/; max-age=31536000; samesite=lax`;
		} catch {
			// Cookies blocked: the choice still applies for the current page view.
		}
	}, []);

	const value = useMemo<I18nContextValue>(
		() => ({
			locale,
			t: (source, vars) => translate(locale, source, vars),
			setLocale,
		}),
		[locale, setLocale],
	);

	return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
};

/** The active locale. */
export const useLocale = (): Locale => useContext(I18nContext).locale;

/**
 * Translate UI copy in a client component:
 *   const t = useT();
 *   <button>{t('Save Changes')}</button>
 */
export const useT = (): TFunction => useContext(I18nContext).t;

/** The local half of a language switch; prefer `useLanguage` for the full flow. */
export const useSetLocale = (): ((locale: Locale) => void) => useContext(I18nContext).setLocale;
