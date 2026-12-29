package kr.wirye.capture

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Looper

/** 화면이 꺼져 있어도 위치를 확인해 포인트 도착을 알립니다. */
class ArrivalService : Service(), LocationListener {
    private val detector = ArrivalDetector()
    private lateinit var store: Store
    private lateinit var notifications: NotificationManager

    override fun onBind(intent: Intent?) = null

    @SuppressLint("MissingPermission") // MainActivity가 권한을 받은 뒤에만 시작합니다.
    override fun onCreate() {
        super.onCreate()
        store = Store(this)
        notifications = getSystemService(NotificationManager::class.java)
        notifications.createNotificationChannel(
            NotificationChannel(RUNNING, "도착 알림 실행 중", NotificationManager.IMPORTANCE_LOW))
        notifications.createNotificationChannel(
            NotificationChannel(ARRIVED, "포인트 도착", NotificationManager.IMPORTANCE_HIGH).apply {
                enableVibration(true)
                vibrationPattern = longArrayOf(0, 400, 200, 400)
            })
        try {
            startForeground(1, running(), ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION)
            val manager = getSystemService(LocationManager::class.java)
            manager.requestLocationUpdates(bestProvider(manager), 3000L, 3f, this, Looper.getMainLooper())
            active = true
        } catch (e: Exception) {
            stopSelf()
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == STOP) {
            stopSelf()
            val stored = org.json.JSONObject(store.loadData()).put("alarm", false)
            store.saveData(stored.toString())
            onStopped?.invoke()
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        active = false
        getSystemService(LocationManager::class.java).removeUpdates(this)
        super.onDestroy()
    }

    override fun onLocationChanged(location: Location) {
        val accuracy = if (location.hasAccuracy()) location.accuracy.toDouble() else 999.0
        for (p in detector.update(store.openPoints(), location.latitude, location.longitude, accuracy)) {
            val open = Intent(this, MainActivity::class.java).putExtra(MainActivity.POINT_ID, p.id)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            notifications.notify(p.id, 2, Notification.Builder(this, ARRIVED)
                .setSmallIcon(R.drawable.ic_pin)
                .setContentTitle("${p.target} ${p.code}에 도착했습니다")
                .setContentText("눌러서 촬영을 시작하세요")
                .setAutoCancel(true)
                .setContentIntent(PendingIntent.getActivity(this, p.id.hashCode(), open,
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
                .build())
        }
    }

    override fun onProviderDisabled(provider: String) = Unit
    override fun onProviderEnabled(provider: String) = Unit

    private fun running(): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val stop = PendingIntent.getService(this, 1, Intent(this, ArrivalService::class.java).setAction(STOP),
            PendingIntent.FLAG_IMMUTABLE)
        return Notification.Builder(this, RUNNING)
            .setSmallIcon(R.drawable.ic_pin)
            .setContentTitle("촬영 포인트를 찾고 있습니다")
            .setContentIntent(open)
            .setOngoing(true)
            .addAction(Notification.Action.Builder(null, "알림 끄기", stop).build())
            .build()
    }

    companion object {
        const val RUNNING = "running"
        const val ARRIVED = "arrived"
        const val STOP = "stop"
        @Volatile var active = false
        var onStopped: (() -> Unit)? = null

        fun bestProvider(manager: LocationManager): String =
            if (android.os.Build.VERSION.SDK_INT >= 31 && manager.hasProvider(LocationManager.FUSED_PROVIDER))
                LocationManager.FUSED_PROVIDER else LocationManager.GPS_PROVIDER
    }
}
