package ai.nodemode.formdam

import android.app.Application

class FormdamApp : Application() {
    val engine: Engine by lazy { Engine(this) }
}
