// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { Suspense, useEffect } from 'react';
import { useSearchParams } from 'next/navigation';
import { Icon, IconName } from '@/common/icons';
import { deliverLoopbackCallback, isLoopbackCallback } from '@/auth/oauth-loopback';
import { OauthStatus } from '@/app/oauth/OauthStatus';
import { useT } from '@/lib/i18n/provider';
import type { TFunction } from '@/lib/i18n';

// The page is public and takes its target from the query string, so it only
// ever talks to a loopback listener. Anything else is refused rather than
// navigated to; the server-side rewrite never sends other URLs here.
const callbackError = (target: string | null, t: TFunction): string | null => {
	if (!target) return t('Missing callback.');
	try {
		if (!isLoopbackCallback(new URL(target))) return t('Invalid callback.');
	} catch {
		return t('Invalid callback.');
	}
	return null;
};

const HandoffStatus = () => {
	const t = useT();
	const params = useSearchParams();
	const target = params.get('url');
	const error = callbackError(target, t);

	useEffect(() => {
		if (error || !target) return undefined;
		void deliverLoopbackCallback(target);
		return undefined;
	}, [error, target]);

	if (error) {
		return <p className="text-center text-sm text-error-text">{error}</p>;
	}

	return (
		<OauthStatus title={t('Thank You')}>
			{t('Authentication successful. You can close this page.')}
		</OauthStatus>
	);
};

const HandoffPage = () => {
	const t = useT();
	return (
		<div className="flex h-full w-full items-center justify-center bg-surface-default p-6">
			<div className="flex flex-col items-center gap-6">
				<div className="flex items-center gap-2">
					<Icon name={IconName.NvidiaLogo} className="h-6 w-6" />
					<span className="text-xl font-semibold text-heading">{t('Auto Ontology')}</span>
				</div>
				<Suspense fallback={null}>
					<HandoffStatus />
				</Suspense>
			</div>
		</div>
	);
};

export default HandoffPage;
