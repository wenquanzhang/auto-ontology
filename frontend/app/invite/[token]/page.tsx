// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { Icon, IconName } from '@/common/icons';
import { getOpenInvitation } from '@/lib/invitations';
import { getServerT } from '@/lib/i18n/server';
import { InviteSetPassword } from './InviteSetPassword';

const InviteInvalid = ({ appName, message }: { appName: string; message: string }) => (
	<div className="flex h-full w-full items-center justify-center bg-surface-default p-6">
		<div className="flex max-w-sm flex-col items-center gap-4 text-center">
			<div className="flex items-center gap-2">
				<Icon name={IconName.NvidiaLogo} className="h-6 w-6" />
				<span className="text-xl font-semibold text-heading">{appName}</span>
			</div>
			<p className="text-sm text-body">{message}</p>
		</div>
	</div>
);

const InvitePage = async ({ params }: { params: Promise<{ token: string }> }) => {
	const { token } = await params;
	const invitation = await getOpenInvitation(token);
	if (!invitation) {
		const t = await getServerT();
		return (
			<InviteInvalid
				appName={t('Auto Ontology')}
				message={t('This invitation is invalid or has expired.')}
			/>
		);
	}
	return <InviteSetPassword token={token} email={invitation.email} kind={invitation.kind} />;
};

export default InvitePage;
