import * as Notifications from 'expo-notifications';

const DEFAULT_CHANNEL_ID = 'max-schedule-reminders';

// Set once at module load so remote pushes arriving while the app is foregrounded
// actually show a banner. If this runs only on permission-request, the first few
// pushes after a cold start can be silently dropped by the expo-notifications queue.
Notifications.setNotificationHandler({
    handleNotification: async () => ({
        shouldShowAlert: true,
        shouldShowBanner: true,
        shouldShowList: true,
        shouldPlaySound: true,
        shouldSetBadge: true,
    }),
});

export async function ensureAppNotificationPermission(): Promise<boolean> {
    const existing = await Notifications.getPermissionsAsync();
    if (existing.status === 'granted') return true;

    const requested = await Notifications.requestPermissionsAsync();
    return requested.status === 'granted';
}

export async function ensureAndroidNotificationChannel() {
    // Android channels are required for scheduled notifications to show reliably.
    // Safe no-op on iOS.
    try {
        await Notifications.setNotificationChannelAsync(DEFAULT_CHANNEL_ID, {
            name: 'Schedule reminders',
            importance: Notifications.AndroidImportance.MAX,
            sound: false,
        } as any);
    } catch {
        // Ignore if channel cannot be created (older clients / web).
    }
}

export async function scheduleScheduleReminder(params: {
    title: string;
    body: string;
    fireDate: Date;
}): Promise<string> {
    await ensureAndroidNotificationChannel();
    const id = await Notifications.scheduleNotificationAsync({
        content: {
            title: params.title,
            body: params.body,
            sound: false,
        },
        trigger: params.fireDate,
    });
    return String(id);
}

export async function cancelScheduleReminder(notificationId: string): Promise<void> {
    if (!notificationId) return;
    try {
        await Notifications.cancelScheduledNotificationAsync(notificationId);
    } catch {
        // Best-effort cancellation.
    }
}

export async function registerNotificationCategories(): Promise<void> {
    try {
        await Notifications.setNotificationCategoryAsync('CHECKIN_CATEGORY', [
            {
                identifier: 'DONE',
                buttonTitle: 'Done ✓',
                options: { opensAppToForeground: false },
            },
            {
                identifier: 'MISSED',
                buttonTitle: 'Missed',
                options: { opensAppToForeground: false },
            },
        ]);
    } catch { /* best-effort */ }
}

