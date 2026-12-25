package dev.wavevision.sensor

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import kotlin.concurrent.thread

class MainActivity : Activity() {

    private lateinit var settings: Settings
    private lateinit var state: TextView
    private lateinit var toggle: Button
    private val main = Handler(Looper.getMainLooper())
    private val refresh = object : Runnable {
        override fun run() {
            draw()
            main.postDelayed(this, 1000)
        }
    }

    override fun onCreate(saved: Bundle?) {
        super.onCreate(saved)
        settings = Settings(this)
        val pad = (22 * resources.displayMetrics.density).toInt()
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad * 2, pad, pad)
        }
        fun add(view: TextView, size: Float = 16f, gap: Int = pad / 2): TextView {
            view.textSize = size
            column.addView(view, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = gap })
            return view
        }
        fun field(label: Int, value: String, type: Int): EditText {
            add(TextView(this).apply { setText(label) }, 13f, pad)
            return add(EditText(this).apply { inputType = type; setText(value) }, gap = 0) as EditText
        }

        add(TextView(this).apply { setText(R.string.app_name) }, 26f, 0)
        add(TextView(this).apply { setText(R.string.intro) })
        val server = field(R.string.server, settings.server, InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI)
        val receiver = field(R.string.receiver, settings.receiver, InputType.TYPE_CLASS_TEXT)
        val code = field(R.string.code, "", InputType.TYPE_CLASS_NUMBER)
        add(Button(this).apply {
            setText(R.string.pair)
            setOnClickListener { pair(server.text.toString(), receiver.text.toString().trim(), code.text.toString()) }
        })
        toggle = add(Button(this).apply { setOnClickListener { switch() } }) as Button
        state = add(TextView(this), 17f, pad)
        setContentView(ScrollView(this).apply { setBackgroundColor(0xFF030712.toInt()); addView(column) })
        if (Build.VERSION.SDK_INT >= 33) requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
    }

    override fun onResume() {
        super.onResume()
        main.post(refresh)
    }

    override fun onPause() {
        main.removeCallbacks(refresh)
        super.onPause()
    }

    private fun draw() {
        toggle.setText(if (SensorService.running) R.string.stop else R.string.start)
        toggle.isEnabled = SensorService.running || settings.token != null
        if (SensorService.running) state.text = SensorService.status
        else if (state.text.isEmpty()) state.setText(if (settings.token == null) R.string.not_paired else R.string.status_off)
    }

    private fun switch() {
        val intent = Intent(this, SensorService::class.java)
        if (SensorService.running) stopService(intent) else startForegroundService(intent)
        state.text = ""
        main.postDelayed({ draw() }, 300)
    }

    private fun pair(server: String, receiver: String, code: String) {
        val base = Rules.server(server) ?: return state.setText(R.string.bad_server)
        if (!Rules.validReceiver(receiver)) return state.setText(R.string.bad_receiver)
        if (SensorService.running) stopService(Intent(this, SensorService::class.java))
        thread {
            val message = try {
                val token = Api(base, null).pair(code.filter(Char::isDigit), "${Build.MODEL} (sensor)")
                settings.server = server.trim()
                settings.receiver = receiver
                settings.token = token
                R.string.paired
            } catch (error: Unauthorized) {
                R.string.bad_code
            } catch (error: Exception) {
                R.string.status_error
            }
            main.post { state.setText(message) }
        }
    }
}
